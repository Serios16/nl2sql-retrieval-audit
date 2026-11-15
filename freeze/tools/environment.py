"""
freeze/tools/environment.py — print the environment the freeze was measured in.

Python version; the installed version of every package the two requirements files pin plus
the unpinned ones the retrieval stack loads (torch, transformers, scipy); architecture and
numpy dispatch via warehouse/verify.py's own functions; and the Hugging Face revision each retrieval
model resolved to from the local cache. Prints identifiers and versions only, never a path.
"""
import importlib.metadata as md
import os
import platform
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "warehouse"))
import verify                      # noqa: E402

PACKAGES = ["duckdb", "numpy", "pandas", "sqlglot", "google-genai", "python-dotenv",
            "chromadb", "rank-bm25", "sentence-transformers", "tiktoken",
            "torch", "transformers", "scipy"]
MODELS = ["sentence-transformers/all-MiniLM-L6-v2", "cross-encoder/ms-marco-MiniLM-L-6-v2"]


def main():
    print(f"python {platform.python_version()}")
    for p in PACKAGES:
        try:
            print(f"package {p} {md.version(p)}")
        except md.PackageNotFoundError:
            print(f"package {p} NOT-INSTALLED")
    print(f"architecture {platform.machine()}")
    print(f"numpy_dispatch {verify.numpy_dispatch()}")
    hub = os.environ.get("HF_HUB_CACHE") or os.path.join(
        os.environ.get("HF_HOME", os.path.expanduser("~/.cache/huggingface")), "hub")
    for m in MODELS:
        ref = os.path.join(hub, "models--" + m.replace("/", "--"), "refs", "main")
        rev = open(ref).read().strip() if os.path.exists(ref) else "NOT-CACHED"
        print(f"hf_model {m} {rev}")
    for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        print(f"env {k} {os.environ.get(k, 'unset')}")


if __name__ == "__main__":
    main()
