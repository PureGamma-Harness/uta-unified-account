# Official documentation capture, 2026-12-11

Base: `6f4cdf42efc9cc8cb3593a6c11742599c62a84df`. Documentation/data only; no financial policy, runtime, signoff or production permission changed.

The frozen request plan names eight official HTTPS documentation URLs. Actual capture used ten unique URLs including two first-party redirects, 3,799,636 response-body bytes, no retries, at most 2 MiB per response and 16 MiB total. Default system proxy and TLS verification were retained. No Authorization/Cookie handler, customer API request or page script execution was added. Original bodies and full extracted text remain private outside Git.

Collector Python exit **1** is retained because Binance PM reached the 2 MiB capture cap and the requested Binance SPAN page resolved to a generic page. The shell recording command exit **0** only means the receipt/stdout/stderr were saved. All HTTP statuses happened to be 200; that does not close either evidence gap. A capped body's SHA256 identifies only the captured prefix. See [responses](responses.json), [separate exit-code receipt](run-result.json), [first stdout](capture.stdout.jsonl), [first stderr](capture.stderr.txt), [assessment](assessment.json), and the [Chinese report and withdrawal manual](../../../docs/official-rule-evidence-20261211.md).

The six complete pages with visible markers support narrow documentation observations only. Marker presence is not a formula, parameter, actual-account or production verification. Old observations remain untouched. See [CSV](traceability.csv) / [JSON](traceability.json) for source/product/mode/API/date/currency/unit/precision/local-policy/conflict/test-ID separation. All unobserved external parameters remain `UNDETERMINED`; local E/MM must not be aliased to external MMR/uniMMR. Existing referenced tests were not executed in this task.

To reproduce, start at the frozen base or inspect the documented data-only delta. Use the exact collector text hash recorded in run-result.json and a fresh private directory/output file; never overwrite this attempt:

```sh
umask 077
mkdir -m 700 /tmp/uta-official-new-scope
cp evidence/sources/official-20261211/collector.py.txt /tmp/uta-official-new-scope/collector.py
python /tmp/uta-official-new-scope/collector.py \
  --plan evidence/sources/official-20261211/request-plan.json \
  --private-dir /tmp/uta-official-new-scope/raw \
  --public-output /tmp/uta-official-new-scope/new-responses.json
```

`/tmp/uta-official-new-scope` must not already exist. The collector uses a 30-second socket timeout and checks a 30-second body-loop deadline; actual requests in this attempt each completed within 3.159 seconds. It does not retry, raise limits, fetch customer endpoints, authenticate, accept cookies, execute HTML or bypass proxy/TLS. It may exit 1 while successfully preserving gaps. Review any new output separately; do not automatically adopt its text as a local rule. No further URL was fetched after the ten-URL budget was reached.

Public excerpts are short. The full HTML, visible text, private error detail and raw-object map are intentionally excluded. A private-directory path is not a customer data source, and raw snapshots grant no right to republish long third-party text. When a source must be withdrawn, mark its assessment WITHDRAWN in a new document commit, retain the original receipt/hash and reason, update traceability, and keep unverified parameters UNDETERMINED. Any authorized private-body removal must target only that scope's exact object manifest and preserve a deletion receipt. No deletion, rule rollback, policy change or signoff was performed.
