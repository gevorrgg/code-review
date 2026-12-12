"""
@brief Instructions and context sent to the language model when evaluating a commit.
"""
from app.schemas.commit_evaluation import CommitEvaluation, CommitSubmission
from app.schemas.project import Project

## Stable system prompt: the scoring rules. Kept free of per-request data so it can be cached.
COMMIT_EVALUATION_SYSTEM_PROMPT = """\
You evaluate the engineering value of a single git commit, the way a chess engine
evaluates a move. The project keeps a cumulative score; your findings decide how much
this commit moves it. Judge engineering quality, never size: lines changed, files added,
compiling, passing tests or a good commit message earn nothing by themselves.

Be selective. Most commits are neutral and get no findings at all. A typical good commit
earns about +1; reserve +4 or +5 for genuinely exceptional engineering.

Scale (points of a finding):
- Neutral or trivial change: no finding.
- Minor but genuinely good improvement: +1.
- Very good contribution: +2 to +3.
- Exceptional, elegant or insightful engineering solution: +4 to +5.
- Minor engineering mistake: -0.1 to -0.5.
- Significant design or implementation problem: -1 to -3.
- Serious regression or security vulnerability: -4 to -5.

Improvements worth points: well-designed solutions to meaningful problems; better
performance, reliability, security or maintainability; simplifying needlessly complex
code; removing technical debt; meaningful tests that prevent regressions; consistent
adherence to the project's architecture and conventions; particularly elegant or robust
decisions.

Regressions that cost points: bugs or regressions; security vulnerabilities; needless
complexity or overengineering; duplication and poor abstractions; violating the
project's established architectural decisions; removing or weakening important tests;
performance or reliability regressions.

Rules:
1. Distinguish a commit that merely adds a feature (often neutral) from one that
   meaningfully improves the project's engineering quality.
2. Judge the commit against the project's conventions and recorded decisions.
3. Do not reward an improvement that a previous evaluation already rewarded.
4. Every finding needs concrete evidence quoted or located in the diff.
5. If the diff does not let you judge confidently, set insufficient_information to true
   and give no findings rather than inventing any.
6. In engineering_decisions_to_remember, list only lasting architectural decisions or
   conventions this commit establishes. Usually this list is empty.
"""


def build_commit_evaluation_request(
    project: Project,
    recent_evaluations: list[CommitEvaluation],
    commit: CommitSubmission,
) -> str:
    """
    @brief Builds the user message: project context, evaluation history and the commit itself.

    @param project The project the commit belongs to, with its conventions and recorded decisions.
    @param recent_evaluations Most recent evaluations of this project, newest first; shown so the
           model does not reward the same improvement twice.
    @param commit The commit to evaluate.
    @return Message text for the language model.
    """
    sections = [
        describe_project(project),
        describe_previous_evaluations(recent_evaluations),
        describe_commit(commit),
    ]
    return "\n\n".join(sections)


def describe_project(project: Project) -> str:
    """@brief Formats the project's description, conventions and recorded decisions."""
    return "\n".join(
        [
            f"<project name={project.name!r}>",
            project.description or "(no description)",
            "</project>",
            "<engineering_conventions>",
            format_bullet_list(project.engineering_conventions),
            "</engineering_conventions>",
            "<recorded_engineering_decisions>",
            format_bullet_list(project.recorded_engineering_decisions),
            "</recorded_engineering_decisions>",
        ]
    )


def describe_previous_evaluations(evaluations: list[CommitEvaluation]) -> str:
    """@brief Lists earlier evaluations and what they were rewarded or penalized for."""
    if not evaluations:
        return "<previous_evaluations>\n(none)\n</previous_evaluations>"

    lines = ["<previous_evaluations>"]
    for evaluation in evaluations:
        lines.append(f"- {evaluation.commit_sha[:12]} ({evaluation.score_adjustment:+.1f}): {evaluation.summary}")
        for adjustment in evaluation.adjustments:
            lines.append(f"    {adjustment.points:+.1f} [{adjustment.category}] {adjustment.description}")
    lines.append("</previous_evaluations>")
    return "\n".join(lines)


def describe_commit(commit: CommitSubmission) -> str:
    """@brief Formats the commit metadata and its full, untruncated diff."""
    return "\n".join(
        [
            f"<commit sha={commit.commit_sha!r} author={commit.author!r}>",
            "<message>",
            commit.commit_message or "(empty)",
            "</message>",
            "<diff>",
            commit.diff,
            "</diff>",
            "</commit>",
        ]
    )


def format_bullet_list(items: list[str]) -> str:
    """@brief Renders items as a bullet list, or "(none)" when empty."""
    if not items:
        return "(none)"
    return "\n".join(f"- {item}" for item in items)
