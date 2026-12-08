"""Download the public, pinned model for the optional MLX experiment."""
from huggingface_hub import snapshot_download

if __name__ == "__main__":
    snapshot_download(
        "mlx-community/Qwen2.5-1.5B-Instruct-4bit",
        revision="8b403126fc14f14cfc99bb4cfa72ecbc129ea677",
        local_dir="runs/qwen-1.5b",
        allow_patterns=["*.json", "*.safetensors", "*.txt"],
    )
