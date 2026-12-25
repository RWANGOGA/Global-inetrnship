"""Curated skill assessments.

The platform already extracts skills from free text, but extraction only says
"I have used this". An assessment turns that claim into evidence an employer
can trust: a fixed bank of questions per skill, a pass mark, and a badge that
records when it was earned.

Content lives in the domain as plain data so it is testable without a database
and can be rendered by the API without a second source of truth. Questions are
deliberately practical (what you would actually do on the job) rather than
trivia, and every answer ships with an explanation so a failed attempt still
teaches something.

Scoring is intentionally simple: percentage of correct answers, pass at 70.
No weighting, no negative marking, no time pressure — the goal is a credible
signal for a student with no work history, not an exam.
"""
from __future__ import annotations

from dataclasses import dataclass

PASS_SCORE = 70


@dataclass(frozen=True)
class Question:
    prompt: str
    options: tuple[str, ...]
    answer: int  # index into options
    explanation: str


@dataclass(frozen=True)
class Assessment:
    skill: str
    title: str
    category: str
    level: str
    pass_score: int
    questions: tuple[Question, ...]


def _q(prompt: str, options: tuple[str, ...], answer: int, explanation: str) -> Question:
    return Question(prompt=prompt, options=options, answer=answer, explanation=explanation)


ASSESSMENTS: tuple[Assessment, ...] = (
    Assessment(
        skill="Figma",
        title="Figma fundamentals",
        category="Design",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "What is a Figma component primarily for?",
                (
                    "Reusing one UI element consistently across screens",
                    "Exporting a file to a printer",
                    "Writing production code automatically",
                    "Managing a team's billing",
                ),
                0,
                "A component is a master element; instances inherit its changes, which keeps repeated UI consistent.",
            ),
            _q(
                "Which feature makes a frame reflow when its content changes?",
                ("Auto layout", "Boolean groups", "Masks", "Smart animate"),
                0,
                "Auto layout applies spacing and direction rules so frames grow, shrink, and wrap with their content.",
            ),
            _q(
                "What are component variants used for?",
                (
                    "Different states or sizes of the same component",
                    "Storing unused designs",
                    "Recording user interviews",
                    "Compressing image assets",
                ),
                0,
                "Variants group related versions — hover, disabled, small, large — under one component so switching is deliberate.",
            ),
            _q(
                "A developer asks for exact spacing values. Where do you read them?",
                (
                    "The inspect panel for the selected frame",
                    "The file name",
                    "The comment count",
                    "The prototype start point",
                ),
                0,
                "The inspect panel exposes dimensions, spacing, colours, and text styles for the selected layer.",
            ),
        ),
    ),
    Assessment(
        skill="UI Design",
        title="Interface design essentials",
        category="Design",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "What contrast ratio does WCAG AA require for normal body text?",
                ("4.5:1", "1.5:1", "2:1", "10:1"),
                0,
                "AA asks for at least 4.5:1 for normal text and 3:1 for large text.",
            ),
            _q(
                "Why do teams use an 8-point spacing scale?",
                (
                    "It creates a consistent visual rhythm across screens",
                    "It makes fonts render faster",
                    "It is required by HTML",
                    "It removes the need for grids",
                ),
                0,
                "A shared spacing scale prevents arbitrary gaps and makes layouts feel related.",
            ),
            _q(
                "What creates visual hierarchy on a page?",
                (
                    "Size, weight, colour, and spacing differences",
                    "Using the same style for every element",
                    "Adding more borders",
                    "Centring all text",
                ),
                0,
                "Hierarchy is contrast between levels: the eye should know what to read first.",
            ),
            _q(
                "An affordance is best described as…",
                (
                    "a visual cue that suggests how an element can be used",
                    "a colour palette",
                    "a loading animation",
                    "a database relationship",
                ),
                0,
                "Buttons that look pressable, fields that look editable — those cues are affordances.",
            ),
        ),
    ),
    Assessment(
        skill="JavaScript",
        title="JavaScript core",
        category="Engineering",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "What is the difference between `const` and `let`?",
                (
                    "A `const` binding cannot be reassigned",
                    "`let` is block scoped, `const` is global",
                    "`const` values are always immutable objects",
                    "There is no difference",
                ),
                0,
                "`const` prevents rebinding the name; it does not deep-freeze the object it points to.",
            ),
            _q(
                "Why prefer `===` over `==`?",
                (
                    "It compares without implicit type coercion",
                    "It is faster in every engine",
                    "It works on objects only",
                    "It converts both sides to strings",
                ),
                0,
                "Strict equality avoids surprises such as `0 == ''` being true.",
            ),
            _q(
                "Which is NOT a Promise state?",
                ("Cancelled", "Pending", "Fulfilled", "Rejected"),
                0,
                "Promises settle as fulfilled or rejected; cancellation is a separate pattern such as AbortController.",
            ),
            _q(
                "What does `array.map(fn)` return?",
                (
                    "A new array with one result per original item",
                    "The original array mutated in place",
                    "A single accumulated value",
                    "A boolean",
                ),
                0,
                "`map` transforms each item and returns a new array of the same length.",
            ),
        ),
    ),
    Assessment(
        skill="React",
        title="React fundamentals",
        category="Engineering",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "Which hook runs side effects after render?",
                ("useEffect", "useState", "useMemo", "useRef"),
                0,
                "Effects handle subscriptions, fetching, and DOM work after the commit.",
            ),
            _q(
                "Why does a list need a stable `key` prop?",
                (
                    "So React can match items between renders",
                    "So CSS can target each row",
                    "So the list sorts automatically",
                    "So state is shared between items",
                ),
                0,
                "Keys are identity. Index keys break when items are inserted or reordered.",
            ),
            _q(
                "Props are best treated as…",
                ("read-only inputs owned by the parent", "mutable local state", "global variables", "CSS classes"),
                0,
                "A component must not mutate its props; changes belong to the owner.",
            ),
            _q(
                "How do you update state from its previous value safely?",
                (
                    "Pass a function: setCount(c => c + 1)",
                    "Read the value from the DOM",
                    "Mutate the state object directly",
                    "Use a global variable",
                ),
                0,
                "The functional updater sees the latest queued state, which avoids stale reads.",
            ),
        ),
    ),
    Assessment(
        skill="Python",
        title="Python essentials",
        category="Engineering",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "Why is a mutable default argument risky?",
                (
                    "It is shared across calls and can accumulate state",
                    "It is slower to parse",
                    "It cannot be a list",
                    "It breaks type hints",
                ),
                0,
                "Defaults are evaluated once, so a list default is the same object on every call.",
            ),
            _q(
                "What does a list comprehension return?",
                ("A new list", "A generator", "A tuple", "A dictionary"),
                0,
                "Square brackets build a list; parentheses would build a generator.",
            ),
            _q(
                "What does `with open(path) as f:` guarantee?",
                (
                    "The file is closed when the block exits",
                    "The file is locked forever",
                    "The content is cached",
                    "The file is compressed",
                ),
                0,
                "The context manager closes the file even if an exception is raised.",
            ),
            _q(
                "What is a virtual environment for?",
                (
                    "Isolating project dependencies",
                    "Speeding up the interpreter",
                    "Compiling Python to C",
                    "Hosting a database",
                ),
                0,
                "Each project gets its own packages and versions, avoiding global conflicts.",
            ),
        ),
    ),
    Assessment(
        skill="SQL",
        title="SQL and relational data",
        category="Data",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "Which clause filters aggregated groups?",
                ("HAVING", "WHERE", "ORDER BY", "LIMIT"),
                0,
                "WHERE filters rows before grouping; HAVING filters after aggregation.",
            ),
            _q(
                "Which join keeps every row from the left table?",
                ("LEFT JOIN", "INNER JOIN", "RIGHT JOIN", "CROSS JOIN"),
                0,
                "A left join returns unmatched left rows with nulls on the right.",
            ),
            _q(
                "What is the usual trade-off of adding an index?",
                (
                    "Faster reads, slower writes and more storage",
                    "Faster writes, slower reads",
                    "No trade-off at all",
                    "Smaller tables",
                ),
                0,
                "Indexes speed lookups but must be maintained on insert and update.",
            ),
            _q(
                "How does TRUNCATE differ from DELETE?",
                (
                    "TRUNCATE removes all rows faster and cannot filter",
                    "TRUNCATE removes one row at a time",
                    "DELETE cannot use a WHERE clause",
                    "They are identical",
                ),
                0,
                "TRUNCATE resets the table wholesale; DELETE supports WHERE and row triggers.",
            ),
        ),
    ),
    Assessment(
        skill="Data Analysis",
        title="Analysis and evidence",
        category="Data",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "Two metrics move together. What can you conclude?",
                (
                    "They are correlated, not necessarily causal",
                    "One causes the other",
                    "The data is wrong",
                    "A third variable is impossible",
                ),
                0,
                "Correlation is a relationship; causation needs a design or a controlled comparison.",
            ),
            _q(
                "Which summary is most robust to extreme outliers?",
                ("Median", "Mean", "Range", "Standard deviation"),
                0,
                "The median depends on position, so a single huge value does not drag it.",
            ),
            _q(
                "Why is dropping every row with a missing value risky?",
                (
                    "It can bias the sample if missingness is not random",
                    "It always makes the dataset too small to open",
                    "It changes column names",
                    "It is not allowed in SQL",
                ),
                0,
                "Complete-case analysis can systematically exclude a group, distorting conclusions.",
            ),
            _q(
                "In an A/B test, a p-value of 0.03 suggests…",
                (
                    "The result is unlikely under the null hypothesis",
                    "The effect size is large",
                    "The change will definitely work in production",
                    "The sample size was too small",
                ),
                0,
                "It measures evidence against the null, not the size or practical importance of the effect.",
            ),
        ),
    ),
    Assessment(
        skill="UX Research",
        title="Research practice",
        category="Design",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "You need to understand why users abandon a form. Best first method?",
                (
                    "Moderated interviews and session observation",
                    "A multiple-choice satisfaction survey",
                    "A competitor pricing page",
                    "An internal team vote",
                ),
                0,
                "Why-questions need rich, contextual evidence; interviews reveal reasoning a survey cannot.",
            ),
            _q(
                "Which is a leading question?",
                (
                    "How much do you love the new dashboard?",
                    "What did you try to do first?",
                    "Where did you get stuck?",
                    "How often do you use this screen?",
                ),
                0,
                "It presumes a positive feeling instead of leaving room for a real answer.",
            ),
            _q(
                "Surveying only existing users introduces…",
                ("survivorship bias", "confirmation bias in coding only", "sampling error of zero", "no bias"),
                0,
                "People who left cannot answer, so the sample over-represents people the product already works for.",
            ),
            _q(
                "A usability test task should be…",
                (
                    "realistic and goal-based, without giving away the UI path",
                    "a tour of every button",
                    "a quiz about the design system",
                    "written by the participant",
                ),
                0,
                "You learn where the interface fails by watching someone pursue a real goal.",
            ),
        ),
    ),
    Assessment(
        skill="Communication",
        title="Workplace communication",
        category="Communication",
        level="Intermediate",
        pass_score=PASS_SCORE,
        questions=(
            _q(
                "What does BLUF mean in a written update?",
                ("Bottom line up front", "Background, links, updates, files", "Brief, long, urgent, final", "Build, launch, use, fix"),
                0,
                "Lead with the decision or ask so a busy reader gets the point immediately.",
            ),
            _q(
                "Which sentence uses active voice?",
                (
                    "The team shipped the release on Friday.",
                    "The release was shipped on Friday.",
                    "The release will have been shipped.",
                    "Shipping was done by the release.",
                ),
                0,
                "The subject performs the action, which is clearer and shorter.",
            ),
            _q(
                "How should you adapt a technical update for a non-technical stakeholder?",
                (
                    "Lead with impact and risk, then offer detail on request",
                    "Include every implementation detail",
                    "Use more acronyms",
                    "Send the raw logs",
                ),
                0,
                "Stakeholders need decisions, outcomes, and what you need from them.",
            ),
            _q(
                "Useful feedback is…",
                (
                    "specific, behavioural, and about the work",
                    "general and about the person",
                    "only positive",
                    "delayed until review season",
                ),
                0,
                "Specific observations can be acted on; personal judgements cannot.",
            ),
        ),
    ),
)

ASSESSMENTS_BY_SKILL: dict[str, Assessment] = {a.skill: a for a in ASSESSMENTS}


def get_assessment(skill: str) -> Assessment | None:
    return ASSESSMENTS_BY_SKILL.get(skill)


def grade(assessment: Assessment, answers: list[int | None]) -> tuple[int, int, bool]:
    """Return (score_percent, correct_count, passed)."""
    total = len(assessment.questions)
    correct = 0
    for index, question in enumerate(assessment.questions):
        answer = answers[index] if index < len(answers) else None
        if answer is not None and int(answer) == question.answer:
            correct += 1
    score = round(correct / total * 100) if total else 0
    return score, correct, score >= assessment.pass_score
