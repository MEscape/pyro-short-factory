# Model benchmark on fixed Pyro cases

| Task | Case | Model | Valid | Score | USD | Seconds |
|---|---|---|---|---|---|---|
| extract_metadata | spoken facts | `anthropic/claude-haiku-5.5` | yes | 1.0 | 0.0001 | 2.9 |
| extract_metadata | spoken facts | `deepseek/deepseek-v4-flash` | yes | 1.0 | 0.0001 | 1.1 |
| speech_cleanup | remove fillers, add nothing | `anthropic/claude-haiku-5.5` | yes | 1.0 | 0.0001 | 1.2 |
| speech_cleanup | remove fillers, add nothing | `google/gemini-2.5-flash-lite` | yes | 1.0 | 0.0000 | 0.5 |
| classify_asset | product photo | `anthropic/claude-haiku-5.5` | yes | 0.2 | 0.0003 | 3.0 |
| classify_asset | product photo | `google/gemini-2.5-flash-lite` | yes | 0.8 | 0.0001 | 0.9 |
| frame_review | finds the defects of a real render | `google/gemini-3.1-pro-preview` | yes | 1.0 | 0.0294 | 22.7 |
| frame_review | finds the defects of a real render | `anthropic/claude-sonnet-5.5` | yes | 1.0 | 0.0144 | 9.8 |
| director_plan | Aldi shot list | `anthropic/claude-sonnet-5.5` | yes | 0.7 | 0.0757 | 44.5 |
| director_plan | Aldi shot list | `google/gemini-3.1-pro-preview` | no: AiError: all candidates failed for direc | 0.0 | 0.0000 | 103.8 |
