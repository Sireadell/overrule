# Overrule

Overrule is a maths answer checker for students whose answer doesn't match the back of the book.

I built it because a wrong answer key looks exactly like a wrong student.

> Who's wrong, you or the book?

Try it: https://overrule-app.vercel.app (no account needed)

You've probably redone a question three times because the book said something else. Usually the book is right. Sometimes it isn't, and nothing on the page tells you which day you're having.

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

I scanned 4,467 calculations across three free textbooks and found 17 printed mistakes like this one. Some are small typos in a table. All 17 are on the [mistakes page](https://overrule-app.vercel.app/findings.html), each with a link to the exact line in the book and a calculation you can run. Each one was checked against the book's own source. None has been reported to the authors yet.

## What it can tell you

| Result | What it means |
|---|---|
| You | Your answer is wrong and the book is right |
| The book | The book's answer is wrong and yours is right |
| Both | Neither answer is right |
| All agree | You and the book have the same answer, written differently or not |
| Can't tell | There isn't enough proof to blame anyone |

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

Once everything is installed, the last command takes a minute or two and ends with `PASS` or `FAIL`. It re-runs the proof for every published mistake and opens the web pages in a real browser.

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

This one comes back as `book_wrong`, with 120 dollars and the calculation behind it. It took 29 seconds in one run on the live site. `student_answer` is optional.

To read a photo, send it to `/api/read` as a form field called `photo` (JPG, PNG or WebP, under 4 MB).

## How accurate it is

The full test has 40 textbook questions, half of them with the answer key changed on purpose. It's still running, so the [accuracy page](https://overrule-app.vercel.app/accuracy.html) has no score on it yet.

An earlier version of the checker caught 8 of 20 planted mistakes in a smaller trial. It blamed the book for 0 of the 19 keys that were correct. Most of the mistakes it missed came back as "can't tell", and one was passed as correct. I chose to let it miss mistakes before letting it accuse a book that's right.

## What this is not

- It isn't a homework solver. It needs an answer to check.
- It doesn't handle essays, proofs or questions that depend on a picture it can't read.
- Two AI models can misread a question the same way, and the calculator can't catch that.
- It hasn't been tested on real handwriting yet, only on computer-made photos in a handwriting font.
- It runs on free AI plans with daily limits. If they run out, you'll see an error and the saved examples will still open.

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
| Real world impact | [The 17 mistakes](https://overrule-app.vercel.app/findings.html) found in two free textbooks |
| AI integration and responsible use | [How the AI is used, and how it's checked](#how-the-ai-is-used-and-how-its-checked) and [What this is not](#what-this-is-not) |
| Design, UX and presentation | [The live site](https://overrule-app.vercel.app). The saved examples open without a login or an AI call |

I ran 28 of the checked answer keys through Adaption's Adaptive Data on December 24, 2026. Their quality score went from 4.0 to 7.7 out of 10, and all 28 right or wrong verdicts stayed the same. The app doesn't use that dataset yet. [sponsor/README.md](sponsor/README.md) has the files and details.

There's no package to install, because this is something you open on a phone. It's free and takes no payments.

The code is MIT licensed. The book excerpts keep their own licences.

> Who's wrong, you or the book?
