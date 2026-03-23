"""Run the sample lead intelligence pipeline locally."""

from app.schemas.pipeline import PipelineRunRequest
from app.services.pipeline import LeadPipelineService


def main() -> None:
    """Run the sample discovery-to-export workflow."""
    result = LeadPipelineService.build().run(PipelineRunRequest())
    print(result.payload.model_dump_json(indent=2))
    print(f"CSV exported to {result.export_path}")
    print(f"JSON exported to {result.export_path.replace('.csv', '.json')}")


if __name__ == "__main__":
    main()
