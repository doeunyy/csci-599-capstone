# Process Log

## AI tools

I used ChatGPT with persona-based prompting to refine my project idea and Claude Code for design, implementation, debugging, testing, and evaluation scripts. I used Codex for independent code review and Gemini 3.8 Flash within TraceLock for code analysis and patch generation.

## Development process

When I upgraded Jekyll and related gems on my personal website, the build and tests passed, but the rendering changed. This led me to develop TraceLock, a LangGraph-based migration agent. I reproduced behavioral changes in Pydantic and introduced Behavioral Fingerprinting to compare behavior before and after upgrades. The LLM proposes patches, while deterministic code evaluates them. I added self-correction, regression test generation, memory, sandbox execution, and user approval, and evaluated TraceLock on real repositories and NumPy.

## AI-generated code

Claude Code Opus 5.5 generated most of the code. I defined the project scope, made design and implementation decisions, and reviewed the generated code and evaluation results. No code was copied or substantially adapted from external sources.

## Verification

I ran 236 automated tests in GitHub CI. I used hidden tests, defined evaluation criteria before running experiments, and repeatedly compared against a baseline using the same LLM. I kept negative results and recorded code hashes. I tested prompt injection and sandbox escape attacks against the deployed app and retested policy bypass vulnerabilities after fixing them.

## What I learned

I realized the importance of independent evaluation data when the success rate dropped from 78% on Claude-generated apps to 17% on Gemini-generated apps. Passing all existing tests did not guarantee preserved behavior, as three of six hidden tests still failed. I also learned not to rely solely on LLM self-evaluation when deterministic verification reduced false success claims from 14 to 3 in 30 runs each.