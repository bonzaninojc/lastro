"""Download the exact local weights used in the document experiment."""
from huggingface_hub import snapshot_download

from document_reader import MODELS

ARTIFACTS = (
    ("docling-project/docling-layout-heron", "8f39ad3c0b4c58e9c2d2c84a38465abf757272d8",
     "docling/docling-project--docling-layout-heron", ["config.json", "model.safetensors", "preprocessor_config.json"]),
    ("docling-project/docling-models", "fc0f2d45e2218ea24bce5045f58a389aed16dc23",
     "docling/docling-project--docling-models", ["model_artifacts/tableformer/*/*"]),
    ("PaddlePaddle/PP-OCRv5_mobile_det", "0d63e78e2b680928f6b1747d76a08db6e645efb7",
     "paddle/PP-OCRv5_mobile_det", ["inference*"]),
    ("PaddlePaddle/latin_PP-OCRv5_mobile_rec", "ab2cd5cc5fa6309be2e5acdfe66eca2c2c127d57",
     "paddle/latin_PP-OCRv5_mobile_rec", ["inference*"]),
)


if __name__ == "__main__":
    for repo, revision, target, files in ARTIFACTS:
        snapshot_download(repo, revision=revision, local_dir=MODELS/target, allow_patterns=files)
