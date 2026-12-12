import { Screen } from "../components/Screen";
import { useNavigate } from "../navigate";

/**
 * Grades by question (`/results/questions`, ADR-68). The app shell story (#1059) adds the
 * route to the walk and the manuals; the screen's content — question tabs, filter chips and
 * one row per answer (FR-UI-97) — is the Grades by question story's (#1075).
 */
export function GradesByQuestion() {
  const navigate = useNavigate();
  return (
    <Screen title="Grades by question">
      <p className="hub-state">Every student's answer to one question, with how each grader marked it.</p>
      <p>
        <button type="button" className="button" onClick={() => navigate("/results")}>
          Back to the results
        </button>
      </p>
    </Screen>
  );
}
