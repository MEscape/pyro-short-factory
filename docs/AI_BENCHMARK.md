# Model benchmark on fixed Pyro cases

| Task | Case | Model | Valid | Score | USD | Seconds |
|---|---|---|---|---|---|---|
| extract_metadata | spoken facts | `anthropic/claude-haiku-5.5` | yes | 0.2 | 0.0001 | 1.4 |
| extract_metadata | spoken facts | `deepseek/deepseek-v4-flash` | yes | 1.0 | 0.0001 | 1.7 |
| speech_cleanup | remove fillers, add nothing | `anthropic/claude-haiku-5.5` | yes | 1.0 | 0.0000 | 0.7 |
| speech_cleanup | remove fillers, add nothing | `google/gemini-2.5-flash-lite` | yes | 1.0 | 0.0000 | 0.4 |
| classify_asset | product photo | `google/gemini-2.5-flash-lite` | yes | 0.8 | 0.0001 | 0.7 |
| classify_asset | product photo | `anthropic/claude-haiku-5.5` | yes | 0.2 | 0.0001 | 1.3 |
| frame_review | finds the defects of a real render | `google/gemini-3.1-pro-preview` | yes | 1.0 | 0.0386 | 37.2 |
| frame_review | finds the defects of a real render | `anthropic/claude-sonnet-5.5` | yes | 1.0 | 0.0162 | 11.9 |
| story_plan | drop the first sentence | `anthropic/claude-sonnet-5.5` | yes | 1.0 | 0.0028 | 1.3 |
| story_plan | drop the first sentence | `google/gemini-3.1-pro-preview` | yes | 1.0 | 0.0054 | 5.1 |
| director_plan | Aldi shot list | `anthropic/claude-sonnet-5.5` | no: AiError: all candidates failed for direc | 0.0 | 0.0000 | 40.4 |
| director_plan | Aldi shot list | `google/gemini-3.1-pro-preview` | yes | 0.7 | 0.1317 | 86.1 |
