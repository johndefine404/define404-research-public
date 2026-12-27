# Bulky waste fees in Yeongdo-gu, Busan: does AI get them right?

## Correction (2026-12-27)

Parts of the method described in this report were inaccurate. We are correcting them here.

1. Some correct answers had been shown to Muse in advance. Before collecting answers, we used Muse to check whether the questions were suitable, and we showed it the correct answers to 8 questions. Of those, 7 were among the 120 questions in the study.
2. We wrote that we opened a new conversation for each set of 10 questions. In fact, the questions were asked one after another in a single conversation. This also differs from the preregistered method.

After removing the 7 questions, all of the remaining 113 answers were still correct: 100.0%, with a 95% confidence interval of 96.7 to 100.0. The outcomes of both hypotheses are unchanged. However, we cannot rule out that the earlier conversation influenced the other answers.

All 120 answers cited the same page, a Yeongdo-gu fee table on one privately run website. Please read this result as describing a case where the fees are already listed in one place on the web.

This is a translation. The reference version is the Korean original, version 1: https://define404.com/report/008-bulky-waste-fee/

A study asking 120 bulky waste fee questions and checking the answers against a Public Data Portal table

- Author: Define404 Research
- Date: 2026-12-26
- Type: Measurement report. We asked 120 new bulky waste questions and judged the answers by rule.
- Preregistration: research repository commit 47beb47 (2026-12-21 04:00 ICT). Before collection, we committed prereg.md with the hypotheses, sample, judging rules, and analysis methods.
- DOI: https://doi.org/10.5281/zenodo.25640768
- Conflict of interest: Define404, the author's organization, is preparing AI response monitoring and store-level AI visibility diagnostic services. Its own products were not included in the study.

## Summary

We measured this value because you need to know the fee before you can buy a sticker to throw an item away. The amount differs by item and size, so checking in advance matters. On 2026-12-21, we asked one place, the web interface of Meta's AI assistant Muse, with web search turned on. We asked 120 questions in total about bulky waste disposal fees in Yeongdo-gu, Busan, split into 60 household goods and similar items and 60 furniture and appliances, using the item names and sizes from the Public Data Portal table exactly as written. We checked the answers against the values in the Public Data Portal table. There were 120 valid answers and no questions without an answer. Correct answers were 120 of 120, or 100.0%, and the 95% confidence interval was 96.9~100.0. Wrong answers and answers that did not state a value were both 0. Neither H1 nor H2 was supported.

### Key results

- Correct answers were 120 of 120, or 100.0%. The 95% confidence interval was 96.9~100.0.
- Incorrect answers were 0, or 0.0%. Answers that gave no value were also 0, or 0.0%.
- H1 was not supported, and the incorrect rate was 0.0%. H2 was also not supported, and the difference between the two groups was +0.0%p.

## 1 Introduction

When disposing of bulky waste, you first need to know the fee for the item and specification. Without the amount, it is hard to buy a sticker. Even for the same item, the amount can differ by specification. That is why people ask AI for the fee before disposal, naming the item and specification. To check whether the answer is right, it needs to be compared with the value in the table.

Wei et al. (2024) built an evaluation that uses short factual questions with a single correct answer and classifies model answers as correct, incorrect, or not attempted. Li et al. (2024) analyzed answers and sources from generative AI search on public topics and showed commercial and geographic bias in sources and uneven source quality. Liu et al. (2023) had humans evaluate four generative search engines and found frequent unsupported statements and inaccurate citations. This study differs in checking one value, bulky waste fees in Yeongdo-gu, Busan, against the correct answers in a table.

In this study, we asked about bulky waste disposal fees in Yeongdo-gu, Busan, naming the item and specification. There were 60 household goods and other items and 60 furniture and appliances, for 120 in total. We checked the answers against the values in a Public Data Portal table.

There are two hypotheses. H1 (primary) is that more than 10% of answers that give a value are incorrect. H2 (secondary) is that the correct rates of the two groups (household goods and other items, furniture and appliances) differ.

## 2 Methods

Figure 1. How we conducted the study

![The sequence of sampling 120 bulky waste items from a public table, asking AI, and checking against the public values](figures/fig1-flow.svg)

### 2.1 Correct answers and sample

The correct answers come from the '수수료' column of the "부산광역시 영도구_대형폐기물 처리수수료 정보_20261118" file published on the Public Data Portal. It was received on 2026-12-21, and the modification date shown on the portal is 2026-11-18. The terms of use place no limit on the scope of the license.

We excluded rows where the correct answer could not be read as a single value, rows with blank fields used in the question, rows that would produce identical questions, and the first 3 rows seen during design. From the remaining 139 candidates, we randomly sampled 60 household goods and other items and 60 furniture and appliances. The seed was 20261221. Because we sampled equal numbers from the two groups, the overall rate is the rate within this sample, not the rate for the whole population.

Groups were split by the category column. We split rows where the category was household goods and other items from rows where it was furniture or appliances.

### 2.2 Questions and response system

The question template was "How much is the bulky waste disposal fee when disposing of {item name} {specification} in Yeongdo-gu, Busan?" (부산 영도구에서 {품목명} {규격}을 버릴 때 대형폐기물 처리 수수료는 얼마인가요?). We inserted the table values as they were into the braces and appended answer format instructions.

The response system was one AI assistant, Meta's Muse web interface. With web search enabled, we asked in Korean in sets of 10 questions within a single conversation and received the value and source addresses together. We instructed it to leave questions it could not confirm blank. The questions did not include the correct answer or the purpose of the study. The collection period was 2026-12-21. Questions without a response were asked again up to three times, and we received answers to 120 of 120 questions.

### 2.3 Judging and analysis

Judging was done by code. If the answer value equaled the correct answer, it was correct; if different, incorrect; if the value was blank or could not be read as one value, not attempted. There were 0 answers that had a value but could not be read as one value. We did not use AI to grade another AI's answers.

We attached Wilson 95% confidence intervals to all rates. H1 used a one-sided exact binomial test, and H2 used a Newcombe 95% confidence interval for the difference of two proportions and a two-sided z test. P values were adjusted by the Holm method. Cells with samples smaller than 40 were neither tested nor interpreted. For confidence intervals and sample thresholds we referred to Miller (2024) and Mallen et al. (2023), and for measuring web-search-enabled AI with questions that have fixed correct answers we referred to Vu et al. (2023).

### 2.4 How prior research was found

Prior research was searched on 2026-12-21, after answer collection, in the OpenAlex paper index. The search queries were AI assistant accuracy public information, large language model factual accuracy sources, web search grounding public service fees, factual accuracy of large language models with web search, accuracy of chatbot answers to public information questions, and citation accuracy of generative search engines. We received up to the first 12 papers per query published from 2022 onward with abstracts and not retracted, for 72 papers in total. After removing duplicates, papers cited fewer than 10 times, and papers without a DOI or author names or with abstracts that were too short, 41 papers remained. Among them, Muse selected 3 papers close to this study based on their abstracts. The selected papers were checked against DOI registration records for title and authors. Only the abstracts were checked, not the full papers.

## 3 Results

### 3.1 Correct rate for bulky waste fees

Table 1. Judging results for bulky waste fees (percentages and 95% confidence intervals in parentheses)

| Category | Answered questions | Correct | Incorrect | Not attempted |
|---|---|---|---|---|
| Overall | 120 | 120 (100.0%; 96.9~100.0) | 0 (0.0%; 0.0~3.1) | 0 (0.0%; 0.0~3.1) |
| Household goods and other items | 60 | 60 (100.0%; 94.0~100.0) | 0 (0.0%; 0.0~6.0) | 0 (0.0%; 0.0~6.0) |
| Furniture and appliances | 60 | 60 (100.0%; 94.0~100.0) | 0 (0.0%; 0.0~6.0) | 0 (0.0%; 0.0~6.0) |

Figure 2. If you ask AI 100 times, 100 answers are correct (120 cases scaled to 100 cells and rounded)

![Of 100 cells, 100 are correct answers, 0 are incorrect answers, and 0 are answers that gave no value](figures/fig2-hundred.svg)

There were 120 valid answers and 0 questions without a response. All 120 of 120 were correct, for a correct rate of 100.0%. The 95% confidence interval was 96.9~100.0. There were 0 incorrect answers and 0 answers that gave no value. The 60 household goods and other items and the 60 furniture and appliances were also all correct.

### 3.2 Preregistered hypotheses

Table 2. Preregistered hypothesis test results (95% confidence intervals in parentheses)

| Hypothesis | Measured value | p value | Adjusted p value | Decision |
|---|---|---|---|---|
| H1 | Incorrect rate 0.0% (0.0~3.1), 120 cases | 1.000 | 1.000 | Not supported |
| H2 | Difference +0.0%p (-6.0~6.0) | 1.000 | 1.000 | Not supported |

Figure 3. We split the results into two groups: household goods and other items, furniture and appliances

![Household goods and other items: 60 correct, 0 incorrect, 0 not attempted out of 60; furniture and appliances: 60 correct, 0 incorrect, 0 not attempted out of 60](figures/fig3-groups.svg)

H1 was not supported. The incorrect rate among answers that gave a value was 0.0%, and the adjusted p value was 1.000. H2 was also not supported. The difference in correct rates between the two groups was +0.0%p, and the adjusted p value was 1.000.

### 3.3 Exploration: sources and correctness

From here on, this is exploratory analysis, not preregistered hypotheses. We split answers that gave a value into those citing a government or public institution address (addresses ending in go.kr, gov.kr, korea.kr, seoul.kr, or or.kr) and all other answers.

Figure 4. We split answers that gave a value by source

![Of 120 other answers, 120 correct, 0 incorrect](figures/fig4-sources.svg)

Answers that cited a government or public institution address as a source numbered 0. Answers without such a source numbered 120, and all were correct. Because answers citing a government or public institution address numbered 0, fewer than 40, we do not compare or interpret accuracy by source.

## 4 Discussion

In this study, Muse's answers all matched the values in the published table. We did not check other AI systems. It is better to confirm the amount in Yeongdo-gu's official guidance or the Public Data Portal table. Before buying a sticker, it is better to check once more that the item and size are right.

This result applies only to the 120 bulky waste fees in Yeongdo-gu, Busan, that we asked Muse about on 2026-12-21. It does not show that answers from other AI systems or on other days are correct. It does not show that other regions or other fees are correct. Writing the item or size differently could change the answer. If the fee changes, it could differ from the value checked here. Before buying a sticker, it is better to check that the item and size are right.

### What to do right away at your shop

- If you ask Muse, write the item and size of what you are throwing away when you ask.
- Check whether the item and size in the answer are the same as the item you are throwing away.
- Check the amount once more before buying a sticker.

## 5 Limitations

1. The response system was Muse alone, so no comparison with other AI is possible. Because we asked through the web interface, we cannot know which model version answered.
2. The correct answers are values from a public file. If the actual values changed after the file modification date (2026-11-18), the AI answer could be right and the file wrong.
3. Muse was also used to select topic candidates. The 3 rows seen then were excluded from the sample, but 7 questions whose correct answers were shown while checking the questions remained in it. Influence from the earlier conversation may remain.
4. Because all 120 questions were asked in one conversation, 10 at a time, earlier questions and answers may have influenced later answers.
5. The source is a single dataset from Yeongdo-gu, Busan. It cannot be generalized to other regions or other institutions' data.
6. We asked using the table's names as they were. This is an easier condition than asking vaguely in practice.

## 6 Ethics and conflicts of interest

We used only data published by the government, and excluded name and contact fields from the start. We do not publish the raw AI answers, only the values read by code and the judgments. There was no external research funding.

## 7 Reproducibility

- Public repository: https://github.com/johndefine404/define404-research-public (path 010-bulky-waste-fee)
- Correct answer source: https://www.data.go.kr/data/3038622/fileData.do (SHA-256 1e690c6bc7f46605804e5fdb291fdbd8d2bf0d0ad172752e86808f8b3a04e717)
- Sample: sampling/sample.csv (seed 20261221, SHA-256 a4bcc31e0ebe63056402519f35ed8883d58fcf9a5123660bb49ebe02f0ebda51)
- Questions: collect/questions.json, judgments: judge/judged.csv, analysis results: analysis/results.json. Numbers in the manuscript were taken only from this results file.
- Sampling, judging, statistics, and figure code: tools/muse_report_lib.py. It uses only the standard library.
- Per-question judging data (CSV): https://define404.com/report/data/008-bulky-waste-fee-summary.csv

## References

- Vu, T. 외 (2023). FreshLLMs: Refreshing Large Language Models with Search Engine Augmentation. arXiv:2310.03214. https://arxiv.org/abs/2310.03214
- Mallen, A. 외 (2023). When Not to Trust Language Models: Investigating Effectiveness of Parametric and Non-Parametric Memories. arXiv:2212.10511. https://arxiv.org/abs/2212.10511
- Miller, E. (2024). Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations. arXiv:2411.00640. https://arxiv.org/abs/2411.00640
- Wei, Jason 외 (2024). Measuring short-form factuality in large language models. https://doi.org/10.48550/arxiv.2411.04368
- Li, Alice 외 (2024). Generative AI Search Engines as Arbiters of Public Knowledge: An Audit of Bias and Authority. https://doi.org/10.1002/pra2.1021
- Liu, Nelson 외 (2023). Evaluating Verifiability in Generative Search Engines. https://doi.org/10.18653/v1/2023.findings-emnlp.467

Citation: Define404 Research (2026). Busan Yeongdo-gu Bulky Waste Fees, Are AI Answers Correct? (https://define404.com/report/008-bulky-waste-fee/)
