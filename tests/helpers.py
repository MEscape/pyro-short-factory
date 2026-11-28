from pyro_studio.project.models import Project, Source, Transcript, Word

SPEECH = [  # (text, start_s, end_s): two sentences with a long pause between them
    ("Das", 0.0, 0.2),
    ("ist", 0.25, 0.4),
    ("laut.", 0.45, 0.9),
    ("Und", 2.0, 2.2),
    ("teuer", 2.25, 2.7),
    ("kaum.", 2.75, 3.2),
]


def make_project(duration_s: float = 4.0, path: str = "x.mp4") -> Project:
    words = tuple(
        Word(id=f"w{i:05d}", text=t, start_us=round(a * 1e6), end_us=round(b * 1e6))
        for i, (t, a, b) in enumerate(SPEECH)
    )
    return Project(
        title="t",
        sources=[
            Source(id="src_1", path=path, sha256="0" * 64, duration_us=round(duration_s * 1e6))
        ],
        transcripts=[
            Transcript(source_id="src_1", language="de", engine="test", ran_on="local", words=words)
        ],
    )
