# Adaptive Data script

We ran two datasets through Adaption's Adaptive Data on December 24, 2026. Two training runs were done on the second (see the end of this page). The app doesn't use either set or either model.

| | Rows | Quality before | Quality after | Files |
|---|---|---|---|---|
| Checked answer keys | 28 | 4.0 | 7.7 | [report.json](report.json), [adapted.jsonl](adapted.jsonl) |
| Rows written by our code | 1,408 | 4.0 | 7.8 | [train.jsonl](train.jsonl), [train_run.json](train_run.json) |

The scores are out of 10 and come from Adaption's own grader.

## The 28 checked keys

`adaptive.py` builds this one from ORCCA:

| | Before | After |
|---|---|---|
| Adaption's quality score, out of 10 | 4.0 | 7.7 |
| Their grade | D | B |

It was estimated at 1 credit. All 28 rewritten answers give the same right or wrong verdict as ours. We compared the verdicts only, so the longer explanations they added aren't checked. The score is their own grader's, and the app doesn't use this data yet.

[report.json](report.json) has the score and [adapted.jsonl](adapted.jsonl) has the rows that came back. The questions are from ORCCA, licensed CC BY 4.0.

The dry run builds the file and sends nothing:

```
python -m sponsor.adaptive
```

It writes `work/sponsor/answer-keys.jsonl`. With the ORCCA rows we have today that is 28 rows, 18 with a wrong key and 10 with a right one. Each row holds a question, the key as printed or as we altered it, and whether that key is right.

With a key in `ADAPTION_API_KEY` and `pip install "adaption>=0.9.0"`:

```
python -m sponsor.adaptive --live                    # uploads, asks for the credit estimate, stops
python -m sponsor.adaptive --live --max-credits 5    # also runs if the estimate is 5 credits or less
```

The second command downloads the finished file and saves Adaption's quality score before and after in `work/sponsor/report.json`. We wrote the calls from Adaption's docs.

We keep prompt rewording off, because a reworded maths question can end up with different numbers. Only ORCCA rows go in unless you add `--all-books`, since APEX Calculus and Discrete Mathematics have non-commercial licences.

## The 1,408 rows

`python -m sponsor.generate` writes them without any AI. Each answer is worked out exactly and checked a second way. 708 rows show a planted wrong key. None of the 40 accuracy test questions are in there, and the run stops if one is.

The run was estimated at 15 credits. We compared the verdict in each rewritten row with ours: 1,361 were the same, one was flagged and turned out to be the same when read, and our check couldn't read the other 46.

## Two AutoScientist training runs

Both used the 1,408 practice rows. The score is Adaption's own win rate, which compares the trained model with the same model untrained.

| Run | Model | Rounds | Trained on | Win rate | Their target |
|---|---|---|---|---|---|
| First, December 24 | Qwen 3.5 2B | 1 | our one-line answers | 0.36 | 0.7 |
| Second, December 25 | Qwen 3.5 4B | 2 | the answers Adaption generated | 0.70 | 0.7 |

We changed the model, the rounds and the text together, so we can't say which one made the difference. We haven't tested either model on the 40 test questions, and the app doesn't use them.

The rows are written and checked by code:

```
python -m sponsor.generate
```

[train_run.json](train_run.json) has the run ids and scores.
