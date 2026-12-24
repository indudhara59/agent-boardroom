"""The people in the room. The website shows the same list from src/lib/team.json."""

from dataclasses import dataclass

# Sender id of the human who leads the meeting.
LEAD_ID = "lead"


@dataclass(frozen=True, slots=True)
class Agent:
    id: str
    name: str
    role: str
    job: str


PROJECT_MANAGER = Agent(
    "project_manager", "Maya", "Project manager", "Runs the discussion and splits up the work"
)

TEAM: tuple[Agent, ...] = (
    PROJECT_MANAGER,
    Agent("researcher", "Jonas", "Researcher", "Finds facts, options and sources"),
    Agent("architect", "Amara", "Architect", "Decides how it should be built"),
    Agent("developer", "Leo", "Developer", "Judges feasibility, effort and technical risk"),
    Agent("qa_security", "Ines", "QA and security", "Challenges ideas and finds weak points"),
    Agent("product_analyst", "Kenji", "Product analyst", "Looks at impact and future use"),
)
