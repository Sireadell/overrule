# Adaptive Data script

`adaptive.py` turns the answer keys we have checked into a dataset for Adaption's Adaptive Data. It has not run against Adaption yet, because we have no API key. We have no quality score to report.

What we have run is the dry run, which builds the file and sends nothing:

```
python -m sponsor.adaptive
```

It writes `work/sponsor/answer-keys.jsonl`. With the ORCCA rows we have today that is 28 rows, 18 with a wrong key and 10 with a right one. Each row holds a question, the key as printed or as we altered it, and whether that key is right.

With a key in `ADAPTION_API_KEY` and `pip install "adaption>=0.9.0"`:

```
python -m sponsor.adaptive --live                    # uploads, asks for the credit estimate, stops
python -m sponsor.adaptive --live --max-credits 5    # also runs if the estimate is 5 credits or less
```

The second command downloads the finished file and saves Adaption's quality score before and after in `work/sponsor/report.json`. We wrote the calls from Adaption's docs on December 24, 2026 and tested them only against a stand-in for their client.

We keep prompt rewording off, because a reworded maths question can end up with different numbers. Only ORCCA rows go in unless you add `--all-books`, since APEX Calculus and Discrete Mathematics have non-commercial licences.

## Could AutoScientist train a small checker from this?

Yes in principle. It trains on an Adaptive Data dataset and reports how often the new model beats the starting one. We are far short of the size it wants: the example in their docs aims for at least 20,000 subject rows, with general rows making up 40% of the final set. They also say many models need a minimum dataset size. We would need thousands more checked keys or their tool for generating extra rows, plus an API key and credits.

The benchmark questions are in this file. A checker trained on it would have to be tested on other questions.
