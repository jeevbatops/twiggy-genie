# AI Usage Log

## Purpose

This log records how AI assistance was used during development of Twiggy Genie. It is intended to be transparent and should be updated by the project owner if additional tools or material changes are made.

## AI-assisted work

AI assistance was used for:

- Breaking down the challenge brief into implementation requirements and a working checklist.
- Discussing the service/API/MCP/agent architecture and implementation sequence.
- Drafting and reviewing Python code for authentication, JWT handling, backend validation and agent orchestration.
- Debugging Python import, runtime, API and model-provider errors based on logs supplied during development.
- Reviewing the evaluation runner and interpreting generated evaluation reports.
- Preparing documentation, setup instructions, architecture diagrams and submission checklists.
- Suggesting test cases and reviewing test output.

## Developer work and verification

The project owner ran the application and commands in the local development environment, supplied code and error output, applied code changes, and executed the test/evaluation commands. The recorded test result in this submission is 18 passing pytest tests. The recorded latest official-intent evaluation is summarized in `README.md`.

## Model/provider usage

- Gemini API with `gemini-3.5-flash-lite` was used for Genie function calling and streaming.
- Provider quota and temporary availability errors occurred during evaluation. These are recorded as provider/runtime limitations and should not be presented as successful agent responses.
- API cost was not captured by the current evaluation instrumentation; no cost figure is claimed.

## Human responsibility

AI-generated suggestions were reviewed and integrated by the project owner. The project owner remains responsible for the submitted source code, security, deployment configuration, test evidence and final claims. No API keys, database passwords or private credentials should be included in this log or repository.
