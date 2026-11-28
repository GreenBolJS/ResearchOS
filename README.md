# ResearchOS

ResearchOS is an autonomous academic research assistant. The long-term goal is to help find, read, organize, and summarize academic papers.

**Status:** Early setup. Only the project structure exists; no AI functionality is implemented yet.

## Project structure

- `researchos/` - main application package
  - `ingestion/` - fetching papers and data
  - `processing/` - cleaning and parsing content
  - `agents/` - research workflows and decision logic
  - `storage/` - saving and loading results
- `tests/` - automated tests
- `data/` - local data (not tracked by Git)

## Setup

Requires Python 3.10 or newer.

1. Clone the repository and enter it:

       git clone <your-repo-url>
       cd ResearchOS

2. Create and activate a virtual environment:

       python3 -m venv venv
       source venv/bin/activate

3. Install dependencies:

       pip install -r requirements.txt

4. Create your local settings file:

       cp .env.example .env

## Running tests

    python -m pytest

## License

To be decided.
