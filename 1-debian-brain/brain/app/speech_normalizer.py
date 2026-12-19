import re


def strip_emojis(text: str) -> str:
    if not text:
        return ""
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "\U00002700-\U000027BF"
        "\U0001F900-\U0001F9FF"
        "\U0001FA70-\U0001FAFF"
        "\U00002600-\U000026FF"
        "\U0000200D"
        "\U0000FE0F"
        "]+",
        flags=re.UNICODE,
    )
    return emoji_pattern.sub("", text)


def normalize_for_speech(text: str) -> str:
    if not text:
        return ""

    s = strip_emojis(text)
    s = re.sub(r"```[\s\S]*?```", " code block omitted. ", s)
    s = re.sub(r"\$\$(.*?)\$\$", r" \1 ", s, flags=re.DOTALL)
    s = re.sub(r"\$(.*?)\$", r" \1 ", s)
    s = s.replace("\\(", " ").replace("\\)", " ")
    s = s.replace("\\[", " ").replace("\\]", " ")
    s = re.sub(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1 over \2", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"square root of \1", s)
    s = re.sub(r"√\(([^)]+)\)", r"square root of \1", s)
    s = s.replace("√", "square root of ")

    latex_map = {
        r"\times": " times ", r"\cdot": " times ", r"\div": " divided by ",
        r"\pm": " plus or minus ", r"\approx": " approximately ", r"\neq": " is not equal to ",
        r"\leq": " is less than or equal to ", r"\geq": " is greater than or equal to ",
        r"\le": " is less than or equal to ", r"\ge": " is greater than or equal to ",
        r"\infty": " infinity ", r"\pi": " pi ", r"\theta": " theta ",
        r"\alpha": " alpha ", r"\beta": " beta ", r"\gamma": " gamma ",
        r"\delta": " delta ", r"\Delta": " delta ", r"\sigma": " sigma ",
        r"\lambda": " lambda ", r"\sum": " the sum of ", r"\int": " the integral of ",
        r"\rightarrow": " approaches ", r"\to": " to ", r"\quad": " ", r"\text": "",
    }
    for k, v in latex_map.items():
        s = s.replace(k, v)

    s = re.sub(r"\^2\b", " squared", s)
    s = re.sub(r"\^\{2\}", " squared", s)
    s = re.sub(r"\^3\b", " cubed", s)
    s = re.sub(r"\^\{3\}", " cubed", s)
    s = re.sub(r"\^\{([^{}]+)\}", r" to the power of \1", s)
    s = re.sub(r"\^([A-Za-z0-9]+)", r" to the power of \1", s)

    s = s.replace("²", " squared").replace("³", " cubed")
    s = s.replace("π", " pi ").replace("×", " times ").replace("÷", " divided by ")
    s = s.replace("±", " plus or minus ").replace("≈", " approximately ")
    s = s.replace("≠", " is not equal to ").replace("≤", " less than or equal to ").replace("≥", " greater than or equal to ")
    s = s.replace("∞", " infinity ")

    s = re.sub(r"(?<=\d|\w)\s*\+\s*(?=\d|\w)", " plus ", s)
    s = re.sub(r"(?<=\d|\w)\s*=\s*(?=\d|\w|-)", " equals ", s)
    s = re.sub(r"(?<=\d)\s*\*\s*(?=\d)", " times ", s)
    s = re.sub(r"(?<=\d)\s*/\s*(?=\d)", " divided by ", s)
    s = re.sub(r"(?<=\d|\w)\s*-\s*(?=\d)", " minus ", s)

    s = re.sub(r"[*_`#>]+", "", s)
    s = s.replace("{", " ").replace("}", " ").replace("\\", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s
