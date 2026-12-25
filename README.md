# Overrule

Overrule is a maths answer checker for students whose answer doesn't match the back of the book.

I built it because a wrong answer key looks exactly like a wrong student.

> Who's wrong, you or the book?

Try it: https://overrule-app.vercel.app (no account needed)

You've probably redone a question three times because the book said something else. Usually the book is right. Sometimes it isn't, and nothing on the page tells you which.

Type the question or take a photo of it, add your answer and the book's answer, and Overrule works the question out again. It only blames the book when a calculation proves the book wrong. When it can't prove that, it says so.

## A real one

ORCCA is a free algebra textbook from Portland Community College. One of its worked solutions asks for this:

```
(20 - 4^2) ÷ (4 - 6)^3
```

The worked solution prints -32. The right answer is -1/2. The solution [drops the division sign](https://github.com/PCCMathSAC/orcca/blob/466b462bf1c20ca264f7b4e6280adffbcad0918f/src/section-order-of-operations.ptx#L583) and multiplies instead. The answer box for the same question has the right value, so the book disagrees with itself.

You can check that with plain Python:

```python
from fractions import Fraction
print(Fraction(20 - 4**2, (4 - 6)**3))
```

It prints `-1/2`.

The final answer can be wrong too. In APEX Calculus, the answer to one surface area exercise is [printed as 18](https://github.com/APEXCalculus/APEXCalculusPTX/blob/34a586965b0f50e36942d78fd688881a171eef90/ptx/sec_surface_area.ptx#L1305). It should be 3/2.

I scanned 4,467 calculations across three free textbooks and ended up with 17 printed mistakes, in two of them. They're all on the [mistakes page](https://overrule-app.vercel.app/findings.html), each with a link to the exact line in the book and a calculation you can run.

- Some are small typos in a table.
- Seven are in ORCCA's source and its 2nd edition, but not in the current 3rd edition. Those entries say so.
- My code flagged 162 places. An AI assistant read each one against the book's source and worked it out again, and most turned out to be fine. One of the 17 was found by reading, because the scan allows for rounding.
- None of the 17 was in the books' public issue lists when I checked on December 24, 2026. I haven't reported them to the authors yet.

The scan is separate from the app. [scan/SOURCES.md](scan/SOURCES.md) explains how it works.

## What it can tell you

| Result | What it means |
|---|---|
| You | Your answer is wrong and the book is right |
| The book | The book's answer is wrong and yours is right |
| Both | Neither answer is right |
| All agree | You and the book have the same answer, written differently or not |
| Can't tell | There isn't enough proof to blame anyone |

## If the slip is yours

You can type in your working, one step on each line. When your answer is wrong, Overrule looks for the first line that doesn't calculate correctly and shows it to you. [This saved example](https://overrule-app.vercel.app/#example-orcca-solve) loses a minus sign at `-7x = 14`.

It only catches steps that don't calculate correctly. If you set the question up wrong but do the sums right, it won't point at a line.

## If you need to show someone

Any result with a proof can be opened as its own page and sent as a link. The page has the question, the answers and the calculation, and whoever opens it can check the question again. It's all inside the link, so nothing is stored.

When the book is wrong, Overrule also writes a correction report for your teacher or the book's authors. You read it, tick that you've reread the question, then copy it. The app doesn't send anything itself.

## How the AI is used, and how it's checked

Two different AI models solve the question separately. Neither one sees the book's answer, your answer or the other model's work, because an AI that has seen the answer key tends to agree with it.

Each model also has to write its answer as a calculation. An ordinary calculator (SymPy, a maths library) runs both. The book is only called wrong if the two models agree, the calculations match, and the difference from the book is real and not just rounding or a different way of writing it.

If the models disagree, a third one is asked, and its answer has to pass the same proof. A fourth job for AI is reading the photo, and you can correct what it read before anything is checked.

## Prove it in a minute

These tests don't use the internet or any AI key.

```
git clone https://github.com/Sireadell/overrule
cd overrule
pip install -r requirements-dev.txt
python -m playwright install chromium
python check.py
```

Once everything is installed, the last command runs more than 400 tests in a minute or two and ends with `PASS` or `FAIL`. It re-runs the proof for every published mistake and opens the web pages in a real browser.

## Run locally

Copy the example settings file and add a Gemini key and a Groq key. Both have free plans.

```
pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn api.index:app
```

Then open http://127.0.0.1:8000.

## Use the API

```
curl -X POST https://overrule-app.vercel.app/api/check \
  -H "Content-Type: application/json" \
  -d '{"question": "A shop sells a jacket for $84 after a 30% discount. What was the original price?", "book_answer": "$109.20", "student_answer": "$120"}'
```

This one comes back as `book_wrong`, with 120 dollars and the calculation behind it. Two runs on the live site took 13 and 29 seconds, on different questions. `student_answer` is optional, and so is `student_work`, the working with one step on each line.

To read a photo, send it to `/api/read` as a form field called `photo` (JPG, PNG or WebP, under 4 MB).

## How accurate it is

The test has 40 textbook questions, half of them with the answer key changed on purpose. On December 25, 27 of them had answers from both Overrule and a single strong AI asked once, so only those 27 are counted.

| | Overrule | One strong AI, asked once |
|---|---|---|
| Wrong keys caught, out of 13 | 8 | 13 |
| Wrong keys passed as correct | 0 | 0 |
| Correct keys blamed, out of 14 | 0 | 0 |
| Couldn't tell | 8 | 0 |

The single AI did better on this test. It caught every changed key and blamed no correct one. Overrule said "can't tell" 8 times, because it won't blame a book without a calculation that proves it. What it gives you that a single answer doesn't is that calculation, which you can run yourself.

The other 13 questions were cut short, mostly by free AI limits. Questions the two solvers disagree on need a third, so they're more likely to be among the missing. With this few questions, a gap of one or two answers means little. The [accuracy page](https://overrule-app.vercel.app/accuracy.html) has the notes.

## What this is not

- It isn't a homework solver. It needs an answer to check.
- It doesn't handle essays, proofs or questions that depend on a picture it can't read.
- The first wrong step is only a check on the calculation. It can't tell you that you chose the wrong method.
- Two AI models can misread a question the same way, and the calculator can't catch that.
- It hasn't been tested on real handwriting yet, only on computer-made photos in a handwriting font.
- It runs on free AI plans with daily limits. If they run out, it tells you so, and the saved examples still open.

## The books

| Book | Author | Licence |
|---|---|---|
| ORCCA | Portland Community College | CC BY 4.0 |
| APEX Calculus | Gregory Hartman and others | CC BY-NC 4.0 |
| Discrete Mathematics: An Open Introduction | Oscar Levin | CC BY-NC-SA 4.0 |

Original source material, products with readable and accessible math content, and other information freely available at pcc.edu/orcca.

Exact versions are in [scan/SOURCES.md](scan/SOURCES.md). These are good books, and I could only check them because their authors publish the source.

## Built for SLAY HACKS

| Judging point | What to open |
|---|---|
| Innovation and originality | [A real mistake in a real textbook](https://overrule-app.vercel.app/findings.html), with the calculation that proves it |
| Technical implementation | [engine/](engine), where two AI models solve the question without seeing the book's answer or each other's, and [tests/](tests) |
| Real world impact | [The 17 mistakes](https://overrule-app.vercel.app/findings.html) found in two free textbooks, and the correction report under any "book is wrong" result |
| AI integration and responsible use | [How the AI is used, and how it's checked](#how-the-ai-is-used-and-how-its-checked) and [What this is not](#what-this-is-not) |
| Design, UX and presentation | [The live site](https://overrule-app.vercel.app). The saved examples open without a login or an AI call |

I used Adaption's Adaptive Data twice on December 24, 2026. The score is from their own grader, out of 10.

| What I sent | Rows | Before | After |
|---|---|---|---|
| Answer keys we had checked | 28 | 4.0 | 7.7 |
| Practice rows written by our code, half with a planted wrong key | 1,408 | 4.0 | 7.8 |

All 28 verdicts in the first set stayed the same. In the second, 1,362 stayed the same and my check couldn't read the other 46. I then ran AutoScientist twice on the second set. The first run trained Qwen 3.5 2B for one round on our one-line answers and scored a 0.36 win rate against the untrained model, on Adaption's own measure. The second trained Qwen 3.5 4B for two rounds on the answers Adaption generated and scored 0.70, which meets its 0.7 target. I haven't tested either model on the 40 test questions, and the app doesn't use them. [sponsor/README.md](sponsor/README.md) has the files and details.

There's no package to install, because this is something you open on a phone. It's free and takes no payments.

The code is MIT licensed. The book excerpts keep their own licences.

> Who's wrong, you or the book?
