# Course generator

Early Python versions of my AI course generator, February to April 2025. You give it a subject, a level and a style. It asks OpenAI models for an outline, then writes the lessons and the quiz questions. The later iOS app is in [Appen](https://github.com/er-fo/Appen).

The code is unchanged, except that I replaced the API keys with `YOUR_OPENAI_API_KEY`.

| Folder | What it is |
|---|---|
| `kod` | Each version in turn, from a prompt filler to a desktop app with a quiz |
| `swift` | The FastAPI backend and the standalone script |

The prompt templates are not included, and the scripts use hardcoded Windows paths, so they will not run as they are.
