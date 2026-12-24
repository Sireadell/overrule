# Where the books come from

We looked for mistakes in three free textbooks. This page lists their licences, what they say about AI, the exact versions we read and how to repeat the scan.

Everything below was checked on December 24, 2026.

| Book | Publisher or author | Licence | Version we read |
|---|---|---|---|
| ORCCA: Open Resources for Community College Algebra | Portland Community College | CC BY 4.0 | [466b462](https://github.com/PCCMathSAC/orcca/tree/466b462bf1c20ca264f7b4e6280adffbcad0918f) |
| APEX Calculus | Gregory Hartman and others | CC BY-NC 4.0 | [34a5869](https://github.com/APEXCalculus/APEXCalculusPTX/tree/34a586965b0f50e36942d78fd688881a171eef90) |
| Discrete Mathematics: An Open Introduction, 4th edition | Oscar Levin | CC BY-NC-SA 4.0 | [1a2005c](https://github.com/oscarlevin/discrete-book/tree/1a2005c6797bec10289f09e706f81c6c4b809a52) |

ORCCA asks for this credit: "Original source material, products with readable and accessible math content, and other information freely available at pcc.edu/orcca." Its names, logos and covers are not under the open licence, and we don't use them.

APEX and Discrete Mathematics allow non-commercial use only. We quote short parts and link to the source line.

## What the books say about AI

We searched the source files of all three books and opened their public pages. We found no statement about AI in any of them. The only related text was in robots.txt files, which tell automated visitors where they may go:

| Site | What its robots.txt says |
|---|---|
| pcc.edu, spot.pcc.edu | Names no AI crawler |
| apexcalculus.com | Lists AI crawlers with everyone else and closes only admin and format pages |
| opentext.uleth.ca | Has no robots.txt |
| discrete.openmathbooks.org | Explains content signals in a comment and sets no rule |

We read the books from their public GitHub repositories, not by crawling these sites.

## Books we left out

- OpenStax: its site doesn't allow its books to be put into AI without permission, so we didn't download or use them.
- Introduction to Modern Statistics (OpenIntro, CC BY-SA 3.0): we read the licence but didn't scan it. Its answers come from R code and the text is in a format our reader doesn't handle.

## What we checked

The first check uses no AI. It recalculates worked steps, puts final answers back into their equations and compares table rows with their formulas.

| Book | Steps in worked lines | Answers put back | Table rows and points | Total | Flags checked against the source |
|---|---|---|---|---|---|
| ORCCA | 1,506 | 575 | 498 | 2,579 | 70 |
| APEX Calculus | 1,452 | 17 | 70 | 1,539 | 79 |
| Discrete Mathematics | 345 | 0 | 4 | 349 | 13 |

The number on the mistakes page, 4,467, is the sum of the totals. It counts calculations and table entries. It doesn't count exercises.

Of the 162 flags, most were rounding, a different but equal form, or our reader misunderstanding the page. An AI assistant read each flag against the source and worked the problem out again. We publish 17 mistakes in all, each with a short proof in Python. We also left out about 24 small slips in working where the book's final answer is right.

This check allows a difference of one in the last decimal place, because some books cut digits off. That means it can't flag the APEX fluid force answer (4.1 ft, should be 4.006 ft). That one was found by reading, and the app's own checker flags it.

The second step collects exercises with a written answer for the app's checker:

| Book | Exercises and parts read | Kept |
|---|---|---|
| ORCCA | 6,189 | 62 |
| APEX Calculus | 3,671 | 779 |
| Discrete Mathematics | 973 | 22 |

ORCCA loses the most. 4,216 of its entries have no question text in the source, 981 change their numbers on every visit and 306 have an answer that the book's own program works out. We have used these exercises for the samples and the benchmark. We have not run the app's checker over whole books.

## Known mistakes

We read the issue lists of all three books on GitHub and found none of the 17 there. We left out mistakes that were already listed, such as [ORCCA issue 547](https://github.com/PCCMathSAC/orcca/issues/547) and [Discrete Mathematics issue 188](https://github.com/oscarlevin/discrete-book/issues/188). The [APEX errata page](http://www.apexcalculus.com/errata), read on 24 December 2026, lists none of ours either. We have not written to any author yet.

Seven of the ORCCA mistakes are in the book's source and an older edition but not in the current 3rd edition. Each one says so.

## Run it again

Clone the three books into one folder as `orcca`, `APEXCalculusPTX` and `discrete-book`, and check out the versions above. The scan reads the files as text and never runs anything in them.

```
set OVERRULE_BOOKS=C:\path\to\that\folder
python -m scan.checks orcca apex discrete
python -m scan.extract orcca apex discrete
python -m scan.run orcca --cap 10
```

The last command uses the app's checker and needs its AI keys. The proofs need neither the books nor a key:

```
python -m pytest tests/test_scan_proofs.py
```
