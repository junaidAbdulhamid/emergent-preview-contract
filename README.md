# Preview Contract

An independent, offline release check inspired by Emergent’s documented distinction between [Preview and Published](https://help.emergent.sh/preview-vs-deployed-separate). A tested preview and the configuration selected for publishing are different artifacts. Preview Contract compares two **hand-authored** public-form manifests before a release; it does not inspect Emergent, assert a product gap, or publish anything.

## Run the example

Requires Python 3.10+ (standard library only). From this directory:

```sh
python3 preview_contract.py preview.json publish.json
python3 -m unittest -v
```

The synthetic pottery-workshop form blocks on three findings: the contact field submits under a different name, the experience default changed, and the session field became optional. The added optional group-booking field is a separate review item. The comparison exits 1 for this fixture, by design. Compare `preview.json` against itself for a clean result.

## Contract

The files must have the same `form_id` and use a stable `id` for each field. The `name` is the key the field submits under, not a display label. Field IDs and names must be unique within each manifest and match `[a-z][a-z0-9_]{0,63}`. Fields declare a `type` (`text`, `integer`, or `boolean`), a boolean `required` flag, and optionally a correctly typed `default`. Omitting a default is distinct from providing an empty string, zero, or false. Defaults are never printed in reports.

- **READY (0):** identical contracts, ignoring field array order.
- **BLOCK (1):** a field was removed, a required field was added, or a matching field's submitted name, type, required flag, or default changed. This is deliberately conservative: update the approved contract only after reviewing the intended change.
- **Invalid input (2):** malformed, mismatched, or unsupported manifests. No comparison is made.
- **REVIEW (3):** no blockers, but an optional field was added.

Findings are sorted by stable field ID with fixed check order. A missing stable ID is reported as removal/addition, not guessed rename. These small files are synthetic, not platform exports. No network, form submission, runtime accessibility checks, schema migration checks, credentials, or actual deployment.
