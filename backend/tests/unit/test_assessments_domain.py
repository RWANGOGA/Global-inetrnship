"""Assessment grading is pure and must not depend on a database."""
from app.domain.assessments import ASSESSMENTS, get_assessment, grade


def test_catalog_is_unique_and_each_skill_has_questions():
    skills = [a.skill for a in ASSESSMENTS]
    assert len(skills) == len(set(skills))
    for assessment in ASSESSMENTS:
        assert len(assessment.questions) >= 4
        assert assessment.pass_score == 70
        for question in assessment.questions:
            assert len(question.options) == 4
            assert 0 <= question.answer < 4


def test_all_correct_scores_one_hundred_and_passes():
    assessment = get_assessment("Figma")
    answers = [q.answer for q in assessment.questions]
    score, correct, passed = grade(assessment, answers)
    assert (score, correct, passed) == (100, len(answers), True)


def test_missing_and_wrong_answers_fail_without_crashing():
    assessment = get_assessment("SQL")
    score, correct, passed = grade(assessment, [])
    assert score == 0 and correct == 0 and passed is False
    wrong = [(q.answer + 1) % 4 for q in assessment.questions]
    score, correct, passed = grade(assessment, wrong)
    assert score == 0 and passed is False


def test_unknown_skill_is_none():
    assert get_assessment("Kubernetes") is None
