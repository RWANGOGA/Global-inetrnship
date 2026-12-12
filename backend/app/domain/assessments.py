"""Skill assessments: a curated question bank and its scoring rules.

Every assessed skill is a taxonomy skill (``app.domain.matching.SKILLS``), so a
badge earned here is a skill the matcher already scores — "verified" adds trust
to an existing signal rather than inventing a new one.

Integrity rules live with the attempt, not the client:

* questions and option order are fixed when the attempt starts and stored
  server-side; the client only ever sees option *text* in shuffled order;
* answers are graded against the stored order, so a reordered or replayed
  payload cannot change which option is correct;
* the correct answers are revealed only in the result of a submitted attempt.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from app.domain.matching import SKILLS

QUESTIONS_PER_ATTEMPT = 5
PASS_MARK = 70  # percent
ADVANCED_MARK = 100  # a perfect sitting earns the "Advanced" badge level
TIME_LIMIT_SECONDS = 10 * 60
RETRY_COOLDOWN_HOURS = 24
BADGE_VALID_DAYS = 730
LATE_GRACE_SECONDS = 30


@dataclass(frozen=True)
class Question:
    id: str
    skill: str
    prompt: str
    options: tuple[str, ...]
    answer: int  # index into ``options``
    explanation: str
    code: str = ""


def _q(qid: str, skill: str, prompt: str, options: list[str], answer: int, explanation: str, code: str = "") -> Question:
    return Question(qid, skill, prompt, tuple(options), answer, explanation, code)


QUESTION_BANK: tuple[Question, ...] = (
    # ---- Python ------------------------------------------------------------
    _q("py-1", "Python", "What does this expression return?", ["4", "3", "2", "It raises an error"], 1,
       "A set keeps unique values only, so {1, 2, 2, 3} has three elements.", "len({1, 2, 2, 3})"),
    _q("py-2", "Python", "Which expression builds a list of the squares of 0 to 4?",
       ["[x**2 for x in range(5)]", "[x^2 for x in range(5)]", "list(x**2, range(5))", "{x**2: range(5)}"], 0,
       "List comprehensions use [expr for item in iterable]; ** is the power operator (^ is bitwise XOR)."),
    _q("py-3", "Python", "What does the last line print?", ["[2]", "[1, 2]", "[1]", "It raises an error"], 1,
       "Default arguments are evaluated once, so the same list is reused between calls.",
       "def add(item, items=[]):\n    items.append(item)\n    return items\n\nadd(1)\nprint(add(2))"),
    _q("py-4", "Python", "Which keyword catches an exception in a try block?", ["catch", "except", "rescue", "handle"], 1,
       "Python uses try / except (with optional else and finally)."),
    _q("py-5", "Python", "What happens when this runs?",
       ["point becomes (9, 2, 3)", "A TypeError is raised", "point becomes [9, 2, 3]", "Nothing happens"], 1,
       "Tuples are immutable; item assignment raises TypeError.", "point = (1, 2, 3)\npoint[0] = 9"),
    _q("py-6", "Python", "What is the value of result?", ["0", "None", "It raises KeyError", '"b"'], 0,
       "dict.get returns the default (second argument) when the key is missing.",
       'scores = {"a": 1}\nresult = scores.get("b", 0)'),
    # ---- JavaScript --------------------------------------------------------
    _q("js-1", "JavaScript", "What does this evaluate to?", ['"null"', '"object"', '"undefined"', '"number"'], 1,
       "A long-standing quirk of the language: typeof null is \"object\".", "typeof null"),
    _q("js-2", "JavaScript", "What does this return?", ["[1, 2, 3]", "[2, 4, 6]", "12", "undefined"], 1,
       "map returns a new array with the callback applied to every element.", "[1, 2, 3].map((n) => n * 2)"),
    _q("js-3", "JavaScript", "What does this evaluate to?", ["true", "false", "TypeError", "NaN"], 1,
       "=== compares type and value without coercion; a number is never strictly equal to a string.", "0 === '0'"),
    _q("js-4", "JavaScript", "Given const list = [1], which statement is true?",
       ["list.push(2) works, but list = [] throws", "Both list.push(2) and list = [] throw",
        "Both work", "list.push(2) throws, but list = [] works"], 0,
       "const prevents re-binding the name, not mutating the object it points to."),
    _q("js-5", "JavaScript", "Where is a variable declared with let visible?",
       ["Everywhere in the file", "Only inside the nearest enclosing block", "Only inside the function, hoisted to the top",
        "Only after the page loads"], 1,
       "let and const are block-scoped; var is function-scoped."),
    _q("js-6", "JavaScript", "What does await do inside an async function?",
       ["Blocks the whole browser until the promise settles", "Pauses that function until the promise settles, then resumes with its value",
        "Converts the promise to a callback", "Runs the promise twice"], 1,
       "await suspends only the async function; the event loop keeps running."),
    # ---- SQL ---------------------------------------------------------------
    _q("sql-1", "SQL", "Which clause filters groups after aggregation?", ["WHERE", "HAVING", "ORDER BY", "LIMIT"], 1,
       "WHERE filters rows before grouping; HAVING filters the aggregated groups."),
    _q("sql-2", "SQL", "Which query returns each department with its number of employees?",
       ["SELECT department, COUNT(*) FROM employees GROUP BY department",
        "SELECT department, COUNT(*) FROM employees",
        "SELECT COUNT(department) FROM employees ORDER BY department",
        "SELECT department FROM employees WHERE COUNT(*) > 0"], 0,
       "Aggregates per group need GROUP BY on the non-aggregated column."),
    _q("sql-3", "SQL", "What does a LEFT JOIN return?",
       ["Only rows that match in both tables", "All rows from the left table, with matching right rows or NULLs",
        "All rows from the right table", "Every combination of rows"], 1,
       "Unmatched left rows are kept, with NULLs in the right table's columns."),
    _q("sql-4", "SQL", "Which keyword removes duplicate rows from a result?", ["UNIQUE", "DISTINCT", "SINGLE", "GROUP"], 1,
       "SELECT DISTINCT collapses identical result rows."),
    _q("sql-5", "SQL", "Why does this query return no rows even when some emails are missing?",
       ["NULL is never equal to anything; use IS NULL", "The column needs an index", "= only works on numbers", "NULL must be quoted"], 0,
       "Comparisons with NULL are unknown, never true. Use WHERE email IS NULL.",
       "SELECT * FROM students WHERE email = NULL;"),
    _q("sql-6", "SQL", "How do you list the newest records first?",
       ["ORDER BY created_at ASC", "ORDER BY created_at DESC", "SORT created_at NEWEST", "GROUP BY created_at"], 1,
       "DESC sorts from largest (latest) to smallest."),
    # ---- Excel -------------------------------------------------------------
    _q("xl-1", "Excel", "Which reference to A1 stays fixed when the formula is copied anywhere?", ["A1", "$A1", "A$1", "$A$1"], 3,
       "The dollar sign locks the column and the row."),
    _q("xl-2", "Excel", "Which formula sums B2:B10 only where A2:A10 is \"Kampala\"?",
       ['=SUMIF(A2:A10,"Kampala",B2:B10)', '=SUM(A2:A10="Kampala")', '=COUNTIF(B2:B10,"Kampala")', '=SUMIF(B2:B10,A2:A10,"Kampala")'], 0,
       "SUMIF(range_to_test, criteria, range_to_sum)."),
    _q("xl-3", "Excel", "You need an exact match lookup returning the 3rd column of A:C. Which formula?",
       ["=VLOOKUP(E2,A:C,3,FALSE)", "=VLOOKUP(E2,A:C,3,TRUE)", "=HLOOKUP(E2,A:C,3)", "=MATCH(E2,A:C,3)"], 0,
       "The last argument FALSE forces an exact match; TRUE does an approximate match on sorted data."),
    _q("xl-4", "Excel", "What is the quickest way to summarise sales by region and month without writing formulas?",
       ["Conditional formatting", "A PivotTable", "Data validation", "Freeze panes"], 1,
       "PivotTables group and aggregate rows interactively."),
    _q("xl-5", "Excel", "B2 contains 50. What does this formula show?", ["Pass", "Fail", "TRUE", "#VALUE!"], 0,
       ">= includes the boundary value.", '=IF(B2>=50,"Pass","Fail")'),
    _q("xl-6", "Excel", "Which function counts cells that are not empty?", ["COUNT", "COUNTA", "COUNTBLANK", "SUM"], 1,
       "COUNT counts numbers only; COUNTA counts any non-empty cell."),
    # ---- Git ---------------------------------------------------------------
    _q("git-1", "Git", "Which command stages every change in the current directory?", ["git commit -a", "git add .", "git push", "git stash"], 1,
       "git add . stages new, modified and deleted files under the current directory."),
    _q("git-2", "Git", "Which command creates a branch called feature and switches to it?",
       ["git branch feature --go", "git checkout -b feature", "git merge feature", "git init feature"], 1,
       "checkout -b (or switch -c) creates and checks out in one step."),
    _q("git-3", "Git", "Which command downloads remote changes without merging them?", ["git pull", "git fetch", "git clone", "git reset"], 1,
       "fetch updates remote-tracking branches; pull is fetch plus merge (or rebase)."),
    _q("git-4", "Git", "How do you safely undo a commit that is already pushed to a shared branch?",
       ["git reset --hard HEAD~1 and force-push", "git revert <commit>", "Delete the repository", "git commit --amend"], 1,
       "revert adds a new commit that undoes the change without rewriting shared history."),
    _q("git-5", "Git", "What is a .gitignore file for?",
       ["Listing files Git should not track", "Hiding commits from teammates", "Deleting old branches", "Storing passwords securely"], 0,
       "Patterns in .gitignore keep build output, secrets and local files out of the repository."),
    _q("git-6", "Git", "What does a merge conflict mean?",
       ["The remote is offline", "Both branches changed the same lines and you must choose the result",
        "The branch name is taken", "Your commit message is too long"], 1,
       "Git cannot pick between two edits to the same lines, so it asks you to resolve them."),
    # ---- React -------------------------------------------------------------
    _q("re-1", "React", "With const [count, setCount] = useState(0), how do you increase count?",
       ["count = count + 1", "setCount(count + 1)", "this.count++", "useState(count + 1)"], 1,
       "State is updated through its setter so React re-renders."),
    _q("re-2", "React", "When does an effect with an empty dependency array run?",
       ["On every render", "After the first render only (cleanup on unmount)", "Never", "Before the component mounts"], 1,
       "useEffect(fn, []) runs once after mount; its returned function runs on unmount."),
    _q("re-3", "React", "Why should items rendered from a list have a key prop?",
       ["It styles the items", "So React can track items between renders", "It is required for onClick", "It sorts the list"], 1,
       "Stable keys let React match items across renders and preserve their state."),
    _q("re-4", "React", "Which statement about props is true?",
       ["A component may modify its props", "Props are read-only inputs passed from the parent",
        "Props are global variables", "Props only accept strings"], 1,
       "Props flow down and are treated as immutable by the child."),
    _q("re-5", "React", "How do you render <Modal /> only when isOpen is true?",
       ["{isOpen && <Modal />}", "<Modal if={isOpen} />", "{if (isOpen) <Modal />}", "<Modal hidden={isOpen} />"], 0,
       "&& short-circuits: when isOpen is false nothing renders."),
    _q("re-6", "React", "What does \"lifting state up\" mean?",
       ["Moving shared state to the closest common parent", "Storing state in localStorage",
        "Using a global variable", "Rendering higher in the page"], 0,
       "Siblings that need the same data read it from a parent that owns it."),
    # ---- APIs --------------------------------------------------------------
    _q("api-1", "APIs", "Which HTTP method is conventionally used to create a new resource?", ["GET", "POST", "DELETE", "HEAD"], 1,
       "POST to a collection creates a member; GET only reads."),
    _q("api-2", "APIs", "Which status code means the requested resource does not exist?", ["200", "301", "404", "500"], 2,
       "404 Not Found; 5xx codes mean the server failed."),
    _q("api-3", "APIs", "What is the difference between 401 and 403?",
       ["They mean the same thing", "401: not authenticated; 403: authenticated but not allowed",
        "401: server error; 403: client error", "401: rate limited; 403: not found"], 1,
       "401 asks for credentials; 403 says the credentials are valid but lack permission."),
    _q("api-4", "APIs", "Which method is idempotent — repeating it leaves the same result?", ["POST", "PUT", "PATCH (always)", "None of them"], 1,
       "PUT replaces a resource; sending it twice has the same effect as once."),
    _q("api-5", "APIs", "Which header tells the server the request body is JSON?",
       ["Accept: text/html", "Content-Type: application/json", "Authorization: JSON", "Cache-Control: json"], 1,
       "Content-Type describes the body being sent; Accept describes what you want back."),
    _q("api-6", "APIs", "Which URL filters placements to Kampala using a query string?",
       ["/placements/Kampala?", "/placements?city=Kampala", "/placements#city=Kampala", "/city=Kampala/placements"], 1,
       "Query parameters follow ? as key=value pairs."),
    # ---- Data Analysis -----------------------------------------------------
    _q("da-1", "Data Analysis", "A few very high incomes skew a dataset. Which figure best describes a typical income?",
       ["Mean", "Median", "Maximum", "Sum"], 1, "The median is robust to extreme values; the mean is pulled toward them."),
    _q("da-2", "Data Analysis", "What should you do first with a new dataset?",
       ["Build the final dashboard", "Check for missing values, duplicates and wrong data types",
        "Delete columns you don't recognise", "Publish the raw file"], 1,
       "Profiling and cleaning come before analysis; errors found later are costlier."),
    _q("da-3", "Data Analysis", "Hours studied and exam score correlate at 0.85. What can you conclude?",
       ["Studying causes higher scores", "There is a strong positive association, not proof of cause",
        "There is no relationship", "Scores cause more studying"], 1,
       "Correlation measures association; causation needs a design that rules out other explanations."),
    _q("da-4", "Data Analysis", "Which chart best compares total applications across five regions?",
       ["Pie chart with 3D effect", "Bar chart", "Scatter plot", "Line chart"], 1,
       "Bars compare magnitudes across categories accurately."),
    _q("da-5", "Data Analysis", "Which chart best shows how monthly sign-ups changed over a year?",
       ["Line chart", "Pie chart", "Table of totals only", "Word cloud"], 0, "Line charts show trends over ordered time."),
    _q("da-6", "Data Analysis", "40 of 200 survey respondents answered \"yes\". What percentage is that?",
       ["4%", "20%", "40%", "80%"], 1, "40 / 200 = 0.2 = 20%."),
    # ---- Statistics --------------------------------------------------------
    _q("st-1", "Statistics", "What is the mean of 2, 4, 6 and 8?", ["4", "5", "6", "20"], 1, "(2 + 4 + 6 + 8) / 4 = 5."),
    _q("st-2", "Statistics", "A test gives p = 0.03 at a 0.05 significance level. What do you do?",
       ["Reject the null hypothesis", "Accept the null hypothesis as proven", "Increase the significance level", "Ignore the result"], 0,
       "p below alpha means the data are unlikely under the null, so you reject it (you never \"prove\" it)."),
    _q("st-3", "Statistics", "What does the standard deviation measure?",
       ["The middle value", "How spread out values are around the mean", "The most common value", "The sample size"], 1,
       "A larger standard deviation means values sit further from the mean."),
    _q("st-4", "Statistics", "Why use random sampling in a survey?",
       ["To guarantee a large sample", "To reduce selection bias", "To avoid needing a questionnaire", "To make results exact"], 1,
       "Every unit having a known chance of selection keeps the sample representative."),
    _q("st-5", "Statistics", "What is the median of 3, 9, 1, 7, 5?", ["3", "5", "7", "9"], 1, "Sorted: 1, 3, 5, 7, 9 — the middle value is 5."),
    _q("st-6", "Statistics", "What is a Type I error?",
       ["Rejecting a null hypothesis that is true", "Failing to reject a false null hypothesis", "A typo in the data", "Using the wrong chart"], 0,
       "Type I is a false positive; Type II is a false negative."),
    # ---- UI Design ---------------------------------------------------------
    _q("ui-1", "UI Design", "What is visual hierarchy?",
       ["Ordering layers in a design file", "Arranging elements so the most important is noticed first",
        "Using as many colours as possible", "Putting the logo at the top"], 1,
       "Size, weight, colour and position guide the eye in order of importance."),
    _q("ui-2", "UI Design", "Roughly what minimum size should a touch target be on mobile?", ["16 px", "24 px", "44 px", "100 px"], 2,
       "Platform guidelines recommend about 44–48 px so taps are reliable."),
    _q("ui-3", "UI Design", "What contrast ratio does WCAG AA require for normal-size body text?", ["2:1", "3:1", "4.5:1", "10:1"], 2,
       "AA requires 4.5:1 for normal text and 3:1 for large text."),
    _q("ui-4", "UI Design", "Why use a consistent spacing scale (for example 4/8/16/24 px)?",
       ["It reduces file size", "It creates rhythm and makes layouts predictable", "It is required by browsers", "It hides alignment errors"], 1,
       "A scale removes arbitrary values and keeps screens consistent."),
    _q("ui-5", "UI Design", "What is wrong with using placeholder text as a field's only label?",
       ["Nothing", "It disappears while typing and hurts accessibility", "It makes the field slower", "Browsers block it"], 1,
       "Once the user types, the hint is gone; screen readers may not announce it either."),
    _q("ui-6", "UI Design", "How many primary (high-emphasis) actions should a single view usually have?",
       ["One clear primary action", "As many as possible", "None", "One per paragraph"], 0,
       "One obvious primary action reduces hesitation; others become secondary."),
    # ---- Monitoring & Evaluation -------------------------------------------
    _q("me-1", "Monitoring & Evaluation", "\"200 farmers trained\" is best described as…", ["An outcome", "An output", "An impact", "A goal"], 1,
       "Outputs are direct products of activities; outcomes are the changes that follow (e.g. new practices adopted)."),
    _q("me-2", "Monitoring & Evaluation", "What does SMART stand for when writing indicators?",
       ["Simple, Measurable, Accurate, Reliable, Timely", "Specific, Measurable, Achievable, Relevant, Time-bound",
        "Strategic, Managed, Assessed, Reported, Tracked", "Specific, Monitored, Agreed, Reviewed, Tested"], 1,
       "SMART indicators can be checked unambiguously within a time frame."),
    _q("me-3", "Monitoring & Evaluation", "What is a baseline?",
       ["The final target", "A measurement taken before the intervention starts", "The project budget", "The donor's logo"], 1,
       "Without a baseline you cannot show change."),
    _q("me-4", "Monitoring & Evaluation", "What is a logframe?",
       ["A photo log of activities", "A matrix linking goal, outcomes, outputs and activities with indicators, verification and assumptions",
        "A timesheet", "A list of staff"], 1, "The logical framework summarises the project's logic and how it will be measured."),
    _q("me-5", "Monitoring & Evaluation", "What are \"means of verification\"?",
       ["The data sources that show an indicator was achieved", "The project's bank statements only",
        "Staff opinions", "The approval signature"], 0, "Attendance registers, surveys and records are typical means of verification."),
    _q("me-6", "Monitoring & Evaluation", "What does a theory of change explain?",
       ["How and why activities are expected to lead to the intended change", "The project's weekly schedule",
        "The organisation's history", "The reporting template"], 0,
       "It makes the causal pathway and assumptions explicit so they can be tested."),
    # ---- Report Writing ----------------------------------------------------
    _q("rw-1", "Report Writing", "What should an executive summary do?",
       ["Repeat the table of contents", "State the key findings and recommendations for a reader who reads nothing else",
        "Describe the methodology in full", "List every source"], 1, "Busy readers decide from the summary alone."),
    _q("rw-2", "Report Writing", "Which recommendation is most useful?",
       ["Things should improve", "The finance office should publish monthly spend reports from March 2026",
        "Consider looking into reporting", "Reporting is important"], 1,
       "Good recommendations name the action, the owner and the time."),
    _q("rw-3", "Report Writing", "Which sentence is in the active voice?",
       ["The data was analysed by the team", "The team analysed the data", "Analysis of the data was done", "The data has been analysed"], 1,
       "Active voice puts the actor first and is usually clearer."),
    _q("rw-4", "Report Writing", "Where do detailed raw data tables usually belong?", ["The title page", "The appendix", "The executive summary", "The headings"], 1,
       "Keep the body readable; put supporting detail in appendices."),
    _q("rw-5", "Report Writing", "Why cite sources in a report?",
       ["To make it longer", "So readers can verify claims and give credit", "Because headings require it", "To avoid writing a summary"], 1,
       "Citations make claims checkable and credit original work."),
    _q("rw-6", "Report Writing", "What are headings for?",
       ["Decoration", "Letting readers scan and find sections quickly", "Increasing the word count", "Replacing paragraphs"], 1,
       "Descriptive headings act as a map of the document."),
)

QUESTIONS_BY_ID: dict[str, Question] = {q.id: q for q in QUESTION_BANK}
_CATEGORY = {s.name: s.category for s in SKILLS}

_ABOUT = {
    "Python": "Core syntax, data structures and common pitfalls.",
    "JavaScript": "Types, scope, arrays and asynchronous code.",
    "SQL": "Filtering, joins, grouping and NULL handling.",
    "Excel": "References, lookups, conditional sums and PivotTables.",
    "Git": "Staging, branching, syncing and safe undo.",
    "React": "State, effects, props and list rendering.",
    "APIs": "HTTP methods, status codes and request headers.",
    "Data Analysis": "Cleaning, summarising and choosing the right chart.",
    "Statistics": "Central tendency, spread, sampling and significance.",
    "UI Design": "Hierarchy, accessibility and layout consistency.",
    "Monitoring & Evaluation": "Indicators, baselines, logframes and theory of change.",
    "Report Writing": "Summaries, recommendations, voice and structure.",
}


def assessed_skills() -> list[str]:
    seen: list[str] = []
    for q in QUESTION_BANK:
        if q.skill not in seen:
            seen.append(q.skill)
    return seen


def catalogue() -> list[dict]:
    return [
        {
            "skill": skill,
            "category": _CATEGORY.get(skill, ""),
            "about": _ABOUT.get(skill, ""),
            "questions": QUESTIONS_PER_ATTEMPT,
            "time_limit_seconds": TIME_LIMIT_SECONDS,
            "pass_mark": PASS_MARK,
        }
        for skill in assessed_skills()
    ]


def draw(skill: str, rng: random.Random | None = None) -> tuple[list[str], dict[str, list[int]]]:
    """Pick the questions for a new attempt and shuffle each one's options."""
    rng = rng or random.SystemRandom()
    pool = [q for q in QUESTION_BANK if q.skill == skill]
    if not pool:
        raise KeyError(skill)
    chosen = rng.sample(pool, min(QUESTIONS_PER_ATTEMPT, len(pool)))
    order: dict[str, list[int]] = {}
    for q in chosen:
        idx = list(range(len(q.options)))
        rng.shuffle(idx)
        order[q.id] = idx
    return [q.id for q in chosen], order


def present(question_ids: list[str], option_order: dict[str, list[int]]) -> list[dict]:
    """The candidate's view: no answers, options in the attempt's order."""
    out = []
    for qid in question_ids:
        q = QUESTIONS_BY_ID[qid]
        order = option_order.get(qid) or list(range(len(q.options)))
        out.append({"id": q.id, "prompt": q.prompt, "code": q.code, "options": [q.options[i] for i in order]})
    return out


@dataclass(frozen=True)
class Graded:
    correct: int
    total: int
    score: int
    passed: bool
    level: str  # "Advanced" | "Verified" | ""
    review: list[dict]


def grade(question_ids: list[str], option_order: dict[str, list[int]], answers: dict[str, int | None]) -> Graded:
    review = []
    correct = 0
    for qid in question_ids:
        q = QUESTIONS_BY_ID[qid]
        order = option_order.get(qid) or list(range(len(q.options)))
        correct_shown = order.index(q.answer)
        chosen = answers.get(qid)
        is_right = isinstance(chosen, int) and chosen == correct_shown
        correct += int(is_right)
        review.append({
            "id": qid,
            "prompt": q.prompt,
            "code": q.code,
            "options": [q.options[i] for i in order],
            "chosen": chosen if isinstance(chosen, int) else None,
            "correct_option": correct_shown,
            "is_correct": is_right,
            "explanation": q.explanation,
        })
    total = len(question_ids)
    score = round(100 * correct / total) if total else 0
    passed = score >= PASS_MARK
    level = ("Advanced" if score >= ADVANCED_MARK else "Verified") if passed else ""
    return Graded(correct, total, score, passed, level, review)
