from app.media.spoken import number_words, spoken_text, spoken_words
from app.media.voice import _say_money, _spoken_form


def test_number_words() -> None:
    assert number_words(185) == "one hundred eighty-five"
    assert number_words(92) == "ninety-two"
    assert number_words(185000) == "one hundred eighty-five thousand"
    assert number_words(2026) == "two thousand twenty-six"


def test_short_money_reads_like_a_creator() -> None:
    assert spoken_text("This new grad offer pays $185K a year.") == "This new grad offer pays a hundred eighty-five K a year."
    assert spoken_text("It pays $61.90/hr.") == "It pays sixty-one ninety an hour."
    assert spoken_text("The posting lists $47–$58/hr.") == "The posting lists forty-seven to fifty-eight an hour."
    assert spoken_text("From $47 – $58/hr, nice.") == "From forty-seven to fifty-eight an hour, nice."
    assert spoken_text("up to $120K/yr") == "up to a hundred twenty K a year"
    assert spoken_text("$120–150K") == "a hundred twenty to a hundred fifty K"
    assert spoken_text("a $50 bonus") == "a fifty dollars bonus"
    assert spoken_text("£50K in London") == "fifty thousand pounds in London"


def test_lexicon_terms() -> None:
    line = "LeetCode, OA, system design, behavioral."
    assert spoken_text(line, "gemini") == "leet code, O.A., system design, behavioral."
    # Kokoro says "OA" as letters; "O A" came out as "oh uh round" (before Voice v2 it was left as is).
    assert spoken_text(line, "kokoro") == "leet code, OA, system design, behavioral."
    assert _spoken_form("The OA round is next.") == "The OA round is next."
    assert spoken_text("What does SWE stand for?", "gemini") == "What does S.W.E. stand for?"
    assert spoken_text("What does SWE stand for?", "kokoro") == "What does S W E stand for?"
    assert spoken_text("Still on LeetCode at 2 a.m.") == "Still on leet code at 2 AM."
    assert spoken_text("up at 2am, again") == "up at 2 AM, again"


def test_resume_is_the_noun_only_after_a_determiner() -> None:
    assert spoken_text("Your resume has one line.") == "Your résumé has one line."
    assert spoken_text('Comment "resume" for the template.') == 'Comment "résumé" for the template.'
    assert spoken_text("their resumes are long") == "their résumés are long"
    assert spoken_text("I resume work Monday") == "I resume work Monday"


def test_spoken_words_keep_one_entry_per_caption_word() -> None:
    for line in ["From $47 – $58/hr, nice at 2 a.m.", "LeetCode, OA, SWE & NYC.", "Your resume pays $185K/yr"]:
        assert len(spoken_words(line)) == len(line.split())
    assert spoken_words("From $47 – $58/hr at 2 a.m.") == ["From", "forty-seven to fifty-eight an hour", "", "", "at", "2", "AM."]


def test_kokoro_keeps_its_old_spelling_rules() -> None:
    assert _spoken_form("An AI and ML PM, SRE in NYC & more") == "An A I and M L P M, S R E in New York City and more"
    # The old long-form money helper is unchanged.
    assert _say_money("The posting lists $47–$58/hr.") == "The posting lists 47 to 58 dollars an hour."
