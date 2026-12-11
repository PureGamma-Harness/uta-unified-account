"""Loaded artifact compatibility for matching's raw native definitions.

These are static source/loaded-code checks. They never construct a database,
start an actor, inspect an existing authority, or grant an activation capability.
"""
from copy import copy
import json
from types import FunctionType
import unittest
from unittest.mock import patch

from uta import matching
from uta.credit_artifact import (CreditArtifactError, _json, _loaded_modules, _static,
    assert_current_credit_artifact, credit_artifact_id, credit_code_artifact,
    parse_credit_artifact)
from uta.decision_audit import code_artifact
from uta.matching import Matcher, _snapshot_supported
from uta.service import ExchangeService
from uta.storage import Database, DurableLedger


HOOK_CALLS = []


def native_matcher(database=None):
    if database is None:
        database = object.__new__(Database)
        database._fence_clock_ns = None
    ledger = object.__new__(DurableLedger)
    ledger.database = database
    exchange = object.__new__(ExchangeService)
    exchange.database, exchange.ledger, exchange.audit = database, ledger, None
    exchange._product_catalog = exchange._portfolio_rules = None
    exchange.clock = FunctionType(matching._BOOK_CLOCK_CODES[0],
                                  matching._BOOK_NATIVE_CONSTRUCTOR.__globals__)
    matcher = object.__new__(Matcher)
    matcher.exchange = exchange
    return matcher


def read_first(self):
    HOOK_CALLS.append("getter")
    raise AssertionError("property getter must not execute during fingerprinting")


def read_second(self):
    HOOK_CALLS.append("other-getter")
    raise AssertionError("property getter must not execute during fingerprinting")


def static_first(value=1):
    return value


def static_second(value=2):
    return value


def class_first(cls):
    return 1


def class_second(cls):
    return 2


class DescriptorOwner:
    pass


class OtherDescriptorOwner:
    pass


class SlotsOwner:
    __slots__ = ("quantity",)


class OtherSlotsOwner:
    __slots__ = ("quantity",)


class HostileDescriptor:
    def __getattribute__(self, name):
        HOOK_CALLS.append("getattribute:" + name)
        raise AssertionError("untrusted attribute hook executed")

    def __repr__(self):
        HOOK_CALLS.append("repr")
        raise AssertionError("untrusted repr hook executed")

    def __get__(self, instance, owner=None):
        HOOK_CALLS.append("descriptor-get")
        raise AssertionError("untrusted descriptor hook executed")


class HostileProperty(property):
    def __getattribute__(self, name):
        HOOK_CALLS.append("property-getattribute:" + name)
        raise AssertionError("property subclass hook executed")


class MatchingNativeArtifactTests(unittest.TestCase):
    def setUp(self):
        HOOK_CALLS.clear()

    def test_decision_and_credit_artifacts_build_roundtrip_and_are_stable(self):
        decision_first, decision_second = code_artifact(), code_artifact()
        self.assertEqual(decision_first, decision_second)
        self.assertEqual(json.loads(json.dumps(decision_first)), decision_first)
        first, second = credit_code_artifact(), credit_code_artifact()
        self.assertEqual(first, second)
        identity, raw = credit_artifact_id(first), _json(first)
        self.assertEqual(parse_credit_artifact(raw, expected_id=identity), first)
        self.assertEqual(assert_current_credit_artifact(first), first)
        self.assertFalse(first["activation_permission"])
        self.assertFalse(first["signed"])

    def test_builtin_descriptor_static_encoding_is_stable_and_preserves_identity(self):
        pairs = (
            (property(read_first), property(read_second)),
            (staticmethod(static_first), staticmethod(static_second)),
            (classmethod(class_first), classmethod(class_second)),
            (vars(DescriptorOwner)["__dict__"], vars(OtherDescriptorOwner)["__dict__"]),
            (vars(SlotsOwner)["quantity"], vars(OtherSlotsOwner)["quantity"]),
        )
        for first, second in pairs:
            with self.subTest(descriptor_type=type(first).__name__):
                encoded = _static(first)
                self.assertEqual(_static(first), encoded)
                self.assertEqual(_json(json.loads(_json(encoded))), _json(encoded))
                self.assertNotEqual(_static(second), encoded)
        self.assertEqual(HOOK_CALLS, [])

    def test_raw_guard_root_is_archived_and_descriptor_change_changes_credit_identity(self):
        root_key = "uta.matching._BOOK_SERVICE_BINDINGS"
        before_functions, before_constants = _loaded_modules(("matching",))
        self.assertIn(root_key, before_constants)
        before_artifact = credit_code_artifact()
        for name in ("_MATCHING_NATIVE_EXCHANGE_DEFINITION", "_MATCHING_NATIVE_DATABASE_DEFINITION",
                     "_MATCHING_NATIVE_LEDGER_DEFINITION", "_MATCHING_NATIVE_AUDIT_DEFINITION",
                     "_BOOK_SERVICE_BINDINGS", "_BOOK_DATABASE_BINDINGS", "_BOOK_LEDGER_BINDINGS",
                     "_BOOK_AUDIT_BINDINGS", "_BOOK_MATCHER_BINDINGS"):
            self.assertNotIn(name, before_artifact["runtime_state_excluded"])
        original_class, members = matching._BOOK_SERVICE_BINDINGS
        changed_members = tuple((name, property(read_first) if name == "product_catalog" else value)
                                for name, value in members)
        self.assertNotEqual(changed_members, members)
        with patch.object(matching, "_BOOK_SERVICE_BINDINGS", (original_class, changed_members)):
            after_functions, after_constants = _loaded_modules(("matching",))
            after_artifact = credit_code_artifact()
            with self.assertRaises(CreditArtifactError) as rejected:
                assert_current_credit_artifact(before_artifact)
            self.assertEqual(rejected.exception.code, "credit_replay_engine_mismatch")
        self.assertEqual(before_functions, after_functions)
        self.assertIn(root_key, after_constants)
        self.assertNotEqual(before_constants[root_key], after_constants[root_key])
        self.assertEqual(before_artifact["source_digest"], after_artifact["source_digest"])
        self.assertNotEqual(credit_artifact_id(before_artifact), credit_artifact_id(after_artifact))
        self.assertEqual(HOOK_CALLS, [])

    def test_unknown_descriptor_rejects_without_getattribute_repr_dict_or_get_hooks(self):
        for value in (HostileDescriptor(), HostileProperty(read_first),
                      property(HostileDescriptor(), doc="explicit fixture doc")):
            with self.subTest(descriptor_type=type(value).__name__):
                with self.assertRaises(CreditArtifactError) as rejected:
                    _static(value)
                self.assertEqual(rejected.exception.code, "credit_artifact_unavailable")
                self.assertEqual(HOOK_CALLS, [])
                original_class, members = matching._BOOK_SERVICE_BINDINGS
                changed = (original_class, members + (("hostile", value),))
                with patch.object(matching, "_BOOK_SERVICE_BINDINGS", changed):
                    with self.assertRaises(CreditArtifactError) as rejected:
                        _loaded_modules(("matching",))
                self.assertEqual(rejected.exception.code, "credit_artifact_unavailable")
                self.assertEqual(HOOK_CALLS, [])

    def test_cyclic_containers_and_property_accessor_closure_fail_within_existing_bound(self):
        cyclic_list = []
        cyclic_list.append(cyclic_list)
        cyclic_dict = {}
        cyclic_dict["self"] = cyclic_dict
        cyclic_property = None
        def getter(self):
            HOOK_CALLS.append("cyclic-getter")
            return cyclic_property
        cyclic_property = property(getter)
        for name, value in (("list", cyclic_list), ("dict", cyclic_dict),
                            ("property-closure", cyclic_property)):
            with self.subTest(cycle=name):
                with self.assertRaises(CreditArtifactError) as rejected:
                    _static(value)
                self.assertEqual(rejected.exception.code, "credit_artifact_unavailable")
                self.assertEqual(HOOK_CALLS, [])

    def test_native_snapshot_eligibility_can_be_checked_without_any_database(self):
        # Populate only the raw component relationships read by the selection
        # gate. __new__ avoids every service/storage constructor and DB access.
        matcher = native_matcher()
        self.assertTrue(_snapshot_supported(matcher))
        self.assertEqual(HOOK_CALLS, [])

    def test_stdlib_database_copy_preserves_native_namespace_and_loaded_identity(self):
        matcher = native_matcher()
        original = matcher.exchange.database
        original.synthetic_copy_marker = "no-database"
        self.assertTrue(_snapshot_supported(matcher))
        namespace = tuple(vars(Database).items())
        loaded = _loaded_modules(("storage", "matching"))
        cloned = copy(original)
        self.assertIs(type(cloned), Database)
        self.assertIsNot(cloned, original)
        self.assertEqual(vars(cloned), vars(original))
        self.assertEqual(tuple(vars(Database)), tuple(name for name, _ in namespace))
        self.assertTrue(all(vars(Database)[name] is value for name, value in namespace))
        self.assertEqual(_loaded_modules(("storage", "matching")), loaded)
        matcher.exchange.database = matcher.exchange.ledger.database = cloned
        self.assertTrue(_snapshot_supported(matcher))

    def test_stdlib_database_subclass_copy_preserves_slots_and_scan_fallback(self):
        class SlottedDatabase(Database):
            __slots__ = ("synthetic_slot",)
        original = object.__new__(SlottedDatabase)
        original._fence_clock_ns = None
        original.synthetic_copy_marker, original.synthetic_slot = "dictionary", "slot"
        namespace = tuple(vars(Database).items())
        cloned = copy(original)
        self.assertIs(type(cloned), SlottedDatabase)
        self.assertEqual(vars(cloned), vars(original))
        self.assertEqual(cloned.synthetic_slot, "slot")
        self.assertEqual(tuple(vars(Database)), tuple(name for name, _ in namespace))
        self.assertTrue(all(vars(Database)[name] is value for name, value in namespace))
        self.assertFalse(_snapshot_supported(native_matcher(cloned)))

    def test_read_only_service_ledger_copies_preserve_native_loaded_identity(self):
        matcher = native_matcher()
        self.assertTrue(_snapshot_supported(matcher))
        namespaces = {cls: tuple(vars(cls).items()) for cls in (ExchangeService, DurableLedger)}
        loaded = _loaded_modules(("service", "storage", "matching"))
        original = matcher.exchange
        view = copy(original)
        self.assertEqual(vars(view), vars(original))
        view.ledger = copy(view.ledger)
        self.assertEqual(vars(view.ledger), vars(original.ledger))
        self.assertIsNot(view, original)
        self.assertIsNot(view.ledger, original.ledger)
        for cls, namespace in namespaces.items():
            self.assertEqual(tuple(vars(cls)), tuple(name for name, _ in namespace))
            self.assertTrue(all(vars(cls)[name] is value for name, value in namespace))
        self.assertEqual(_loaded_modules(("service", "storage", "matching")), loaded)
        matcher.exchange = view
        self.assertTrue(_snapshot_supported(matcher))

    def test_service_ledger_subclass_copies_preserve_slots_and_scan_fallback(self):
        for base in (ExchangeService, DurableLedger):
            with self.subTest(base=base.__name__):
                class Slotted(base):
                    __slots__ = ("synthetic_slot",)
                matcher = native_matcher()
                original = object.__new__(Slotted)
                source = matcher.exchange if base is ExchangeService else matcher.exchange.ledger
                vars(original).update(vars(source))
                original.synthetic_slot = "preserved-slot"
                namespace = tuple(vars(base).items())
                cloned = copy(original)
                self.assertIs(type(cloned), Slotted)
                self.assertEqual(vars(cloned), vars(original))
                self.assertEqual(cloned.synthetic_slot, "preserved-slot")
                self.assertEqual(tuple(vars(base)), tuple(name for name, _ in namespace))
                self.assertTrue(all(vars(base)[name] is value for name, value in namespace))
                if base is ExchangeService:
                    matcher.exchange = cloned
                else:
                    matcher.exchange.ledger = cloned
                self.assertFalse(_snapshot_supported(matcher))
