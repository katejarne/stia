"""One module per dataset. Each exposes `parse(data_dir) -> ParsedDataset`."""

from . import eemo_bench, emod, gaped, oasis

PARSERS = {
    "GAPED": gaped.parse,
    "OASIS": oasis.parse,
    "EMOd": emod.parse,
    "EEmo-Bench": eemo_bench.parse,
}
