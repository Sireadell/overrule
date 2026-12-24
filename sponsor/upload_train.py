"""Uploads sponsor/train.jsonl to Adaption so AutoScientist can train on it. Starts no training.

    python -m sponsor.upload_train
"""
from dotenv import load_dotenv

from scan.books import ROOT

from .adaptive import wait_rows


def main():
    load_dotenv(ROOT / ".env")
    from adaption import Adaption
    client = Adaption()
    did = client.datasets.upload_file(str(ROOT / "sponsor" / "train.jsonl")).dataset_id
    print("dataset", did, "rows", wait_rows(client, did))
    try:
        rec = client.autoscientist.recommend_hyperparams(dataset_id=did, model="Qwen/Qwen3-4B-Base")
        print(rec)
    except Exception as e:
        print("recommendation failed:", str(e)[:600])


if __name__ == "__main__":
    main()
