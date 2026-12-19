import type { TestRubric, TestRubricQuestion, TestRubricsDoc } from "../api";
import { ReadScreen } from "../components/ReadScreen";
import { scoreText } from "../gradeRange";
import { useNavigate } from "../navigate";
import { useSelection } from "../selection";
import { useScreenRead } from "../useScreenRead";
import {
  packageName,
  questionLabel,
  questionTypeLabel,
  scoreMethodLabel,
} from "../wizard/vocabulary";
import { plural } from "../components/ui/format";
import { RubricMatrix, type RubricRow } from "../components/ui/Data";
import "../styles/screens/test-rubrics.css";

/**
 * The test and its rubrics (FR-CONSOLE-104, FR-UI-61): the test the console grades, as the
 * teacher reads it — the questions with their paper wording and answer options, and under
 * each question every grading point with its score levels, points and descriptions, then
 * the grade policy. It matters most for a test imported from a backup (Route B), which has
 * no draft to review: before this screen the only rendering of such a test was its PDF.
 *
 * The screen reads and writes nothing else: the document is the same package the run grades
 * against, so the questions here and the marks on Results cannot disagree. A test whose
 * question wording was not stored with it (an inventory that was never confirmed) still
 * shows its rubrics — under a question named by its number, with a line saying the wording
 * is not held.
 */

/** A question's heading: "Question 1" for a `Q1`-shaped id, the id itself otherwise. */
function questionTitle(question: TestRubricQuestion): string {
  const labelled = questionLabel(question.question_id);
  return labelled !== question.question_id.trim() ? labelled : `Question ${question.number}`;
}

/** A question's type and points, in the order a teacher reads them. */
function questionMeta(question: TestRubricQuestion): string {
  const parts: string[] = [];
  if (question.question_type !== "") {
    parts.push(questionTypeLabel(question.question_type));
  }
  if (question.points !== null) {
    parts.push(`${scoreText(question.points)} points`);
  }
  if (question.rubric_type !== "") {
    parts.push(`Rubric type: ${question.rubric_type}`);
  }
  return parts.join(" · ");
}

/** A grading point's method in teacher words ("marked through its parts" for a composite)
 * and its points. The scoring model itself is never served here: `CT-AGG-09` keeps the
 * console from reading it, so the distinction it makes is the package's, not a screen's. */
function rubricMeta(rubric: TestRubric): string {
  const parts: string[] = [];
  const method = scoreMethodLabel(rubric.score_method);
  if (method !== "") {
    parts.push(method);
  }
  if (rubric.points !== null) {
    parts.push(`${scoreText(rubric.points)} points`);
  }
  return parts.join(" · ");
}

/**
 * A grading point's teacher name (FR-UI-81, CLR-ID): never its criterion id. The package
 * stores no teacher-facing name (the FR-CONSOLE-106 gap), so a point is named from its
 * place in the question — the question itself when it is the only point, "part n" when the
 * question has several, and the parts of a composite point numbered under it.
 */
export function rubricName(question: TestRubricQuestion, rubric: TestRubric): string {
  return positionName(
    questionTitle(question),
    question.rubrics.map((r) => ({ id: r.criterion_id, parent: r.component_of ?? "" })),
    rubric.criterion_id,
  );
}

/**
 * The position-naming rule itself, over any question's grading points (`points` are that
 * one question's points in order, each with the composite it is a part of, or ""). Shared by
 * Test & rubrics and the draft review, so a point reads the same name on both screens.
 */
export function positionName(
  title: string,
  points: { id: string; parent: string }[],
  id: string,
): string {
  const point = points.find((p) => p.id === id);
  const parent = point?.parent ?? "";
  if (parent !== "") {
    const siblings = points.filter((p) => p.parent === parent);
    return `${title}, part ${siblings.findIndex((p) => p.id === id) + 1}`;
  }
  if (points.some((p) => p.parent === id)) {
    return `${title}, whole question`;
  }
  const tops = points.filter((p) => p.parent === "");
  return tops.length > 1 ? `${title}, part ${tops.findIndex((p) => p.id === id) + 1}` : title;
}

/** A question's leveled grading points as matrix rows, levels ordered low → high. */
function matrixRows(question: TestRubricQuestion): RubricRow[] {
  return question.rubrics
    .filter((rubric) => rubric.score_levels.length > 0)
    .map((rubric) => ({
      id: rubric.criterion_id,
      name: rubricName(question, rubric),
      levels: [...rubric.score_levels]
        .sort((a, b) => a.points - b.points)
        .map((level) => ({
          name: level.name,
          points: plural(scoreText(level.points), "point"),
          descriptor: level.descriptor,
        })),
    }));
}

/**
 * The grade policy as a threshold bar (FR-UI-81): one segment per grade from its lowest
 * total to the next grade's, in the package's own grade names, with the thresholds in words
 * underneath so the bar is never the only signal (CT-UI-10).
 */
function ThresholdBar({ doc }: { doc: TestRubricsDoc }) {
  const total = doc.total_points;
  const rows = [...doc.grades.rows].sort((a, b) => a.lowest_total - b.lowest_total);
  return (
    <div className="threshold">
      {total !== null && total > 0 && rows.length > 0 && (
        <div className="threshold-bar" aria-hidden="true">
          {rows.map((row, i) => {
            const end = rows[i + 1]?.lowest_total ?? total;
            const share = Math.max(0, Math.min(end, total) - row.lowest_total) / total;
            return (
              <span
                key={row.grade}
                className={`threshold-segment tone-${Math.min(i, 3)}`}
                style={{ flexGrow: share, flexBasis: 0 }}
              />
            );
          })}
        </div>
      )}
      <ul className="threshold-legend">
        {rows.map((row, i) => (
          <li key={row.grade} data-field="grade-threshold">
            <span className={`threshold-swatch tone-${Math.min(i, 3)}`} aria-hidden="true" />
            <span className="step-name">{row.grade}</span>
            <span className="step-note">
              at least {scoreText(row.lowest_total)}
              {total !== null ? ` of ${scoreText(total)}` : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function TestRubrics({ params }: { params?: URLSearchParams }) {
  const selection = useSelection();
  const navigate = useNavigate();
  // The address's version ref wins (Results links the exact version its run graded), but
  // only while it belongs to the selected package: switching the package in the header
  // must not keep showing the old test. Otherwise the server resolves the selected
  // package's published version; with neither, the read answers the "no test is loaded"
  // document rather than refusing.
  const version = params?.get("package_version") ?? "";
  const packageId = selection.packageId ?? params?.get("package") ?? "";
  const versionPackage = version.split("@")[0] ?? "";
  const useVersion = version !== "" && (packageId === "" || packageId === versionPackage);
  const query: Record<string, string> = useVersion
    ? { package_version: version }
    : packageId !== ""
      ? { package: packageId }
      : {};
  const read = useScreenRead<TestRubricsDoc>("/api/v1/packages/test", query);

  return (
    <ReadScreen title="The test and its rubrics" read={read}>
      {(doc) =>
        doc.package_version_id === null ? (
          <section className="panel" aria-label="No test loaded yet">
            <p>{doc.note ?? "No test is loaded in this console yet."}</p>
            <a
              className="button"
              href="#/package"
              onClick={(event) => {
                event.preventDefault();
                navigate("/package");
              }}
            >
              Go to the test package
            </a>
          </section>
        ) : (
          <>
            <p className="page-subtitle">
              Your test and your rubric: the only rules the AI graders apply.
            </p>
            <p className="hub-state" data-field="package-version">
              {packageName(doc.package_id)} {doc.package_version}
              {doc.approved_by !== null && doc.approved_by !== ""
                ? ` — approved by ${doc.approved_by}`
                : ""}
              {doc.approved_on !== null && doc.approved_on !== ""
                ? ` on ${doc.approved_on}`
                : ""}
              {doc.total_points !== null
                ? ` · ${scoreText(doc.total_points)} points in total`
                : ""}
            </p>
            <section className="panel" aria-label="How the marks become a grade">
              <h2>How the marks become a grade</h2>
              {doc.grades.plain_language !== "" && <p>{doc.grades.plain_language}</p>}
              {doc.grades.rows.length > 0 && <ThresholdBar doc={doc} />}
            </section>
            <div data-field="rubrics.questions">
            {doc.questions.map((question) => (
              <section
                className="panel"
                key={question.question_id}
                aria-label={questionTitle(question)}
              >
                <h2>{questionTitle(question)}</h2>
                <p className="outline-meta" data-field="question-points">{questionMeta(question)}</p>
                {question.text !== "" ? (
                  <p>{question.text}</p>
                ) : (
                  <p className="step-note">
                    The paper&apos;s wording of this question was not stored with the
                    test.
                  </p>
                )}
                {question.options.length > 0 && (
                  <ul className="outline-options">
                    {question.options.map((option) => (
                      <li key={option.option_id}>{option.label}</li>
                    ))}
                  </ul>
                )}
                {matrixRows(question).length > 0 && (
                  <RubricMatrix rows={matrixRows(question)} />
                )}
                <ul className="rubric-notes">
                  {question.rubrics.map((rubric) => (
                    <li key={rubric.criterion_id} data-field="criterion">
                      <span className="step-name">{rubricName(question, rubric)}</span>
                      <span className="outline-meta"> — {rubricMeta(rubric)}</span>
                      {rubric.score_levels.length === 0 && (
                        <span className="step-note">
                          {" "}
                          Each part is a line of its own.
                        </span>
                      )}
                      {rubric.construct_tag !== "" && (
                        <span className="step-note"> {rubric.construct_tag}</span>
                      )}
                      {rubric.why !== "" && (
                        <span className="step-note">
                          {" "}
                          Why the levels sit where they do: {rubric.why}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            </div>
            {doc.note !== null && <p className="panel">{doc.note}</p>}
          </>
        )
      }
    </ReadScreen>
  );
}
