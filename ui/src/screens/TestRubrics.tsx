import type { TestRubric, TestRubricQuestion, TestRubricsDoc } from "../api";
import { ReadScreen } from "../components/ReadScreen";
import { scoreText } from "../gradeRange";
import { useNavigate } from "../navigate";
import { useSelection } from "../selection";
import { lineLabel } from "../state/model";
import { useScreenRead } from "../useScreenRead";
import {
  packageName,
  questionLabel,
  questionTypeLabel,
  scoreMethodLabel,
} from "../wizard/vocabulary";
import { plural } from "../components/ui/format";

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
            <p className="hub-state">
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
              {doc.grades.rows.length > 0 && (
                <ul className="rows-list">
                  {doc.grades.rows.map((row) => (
                    <li key={row.grade}>
                      <span className="step-name">{row.grade}</span>
                      <span className="step-note">
                        at least {scoreText(row.lowest_total)}
                        {doc.total_points !== null
                          ? ` of ${scoreText(doc.total_points)}`
                          : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            {doc.questions.map((question) => (
              <section
                className="panel"
                key={question.question_id}
                aria-label={questionTitle(question)}
              >
                <h2>{questionTitle(question)}</h2>
                <p className="outline-meta">{questionMeta(question)}</p>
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
                {question.rubrics.map((rubric) => (
                  <div className="outline-entry" key={rubric.criterion_id}>
                    <h3>
                      {lineLabel({
                        label: questionTitle(question),
                        criterion_id: rubric.criterion_id,
                      })}
                    </h3>
                    <p className="outline-meta">{rubricMeta(rubric)}</p>
                    {rubric.construct_tag !== "" && <p>{rubric.construct_tag}</p>}
                    {rubric.why !== "" && (
                      <p className="step-note">
                        Why the levels sit where they do: {rubric.why}
                      </p>
                    )}
                    {rubric.score_levels.length > 0 ? (
                      <ul className="outline-options">
                        {rubric.score_levels.map((level) => (
                          <li key={level.name}>
                            {level.name} ({plural(scoreText(level.points), "point")})
                            {level.descriptor !== "" ? ` — ${level.descriptor}` : ""}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="step-note">
                        Marked through its parts: each part is a line of its own.
                      </p>
                    )}
                  </div>
                ))}
              </section>
            ))}
            {doc.note !== null && <p className="panel">{doc.note}</p>}
          </>
        )
      }
    </ReadScreen>
  );
}
