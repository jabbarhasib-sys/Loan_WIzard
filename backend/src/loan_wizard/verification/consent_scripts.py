"""The exact consent wording shown or spoken to the applicant, per language.

The script version includes a hash of the wording, so any edit changes the version
recorded on every consent result. Hindi, Kannada and Hinglish texts are demo
translations: have a native speaker and your compliance lead review them before
real use.
"""

from __future__ import annotations

from loan_wizard.hashing import sha256_hex
from loan_wizard.schemas import ConsentResult, Language
from loan_wizard.schemas.verification import ConsentScript

PROMPTS: dict[Language, str] = {
    Language.ENGLISH: (
        "Do you agree that we may use the details you entered to assess this demo "
        "loan application? Please say yes or no."
    ),
    Language.HINDI: (
        "क्या आप सहमत हैं कि आपके दर्ज किए गए विवरण का उपयोग इस डेमो ऋण आवेदन के "
        "मूल्यांकन के लिए किया जाए? कृपया \u2018हाँ\u2019 या \u2018नहीं\u2019 कहें।"
    ),
    Language.KANNADA: (
        "ಈ ಡೆಮೊ ಸಾಲದ ಅರ್ಜಿಯ ಮೌಲ್ಯಮಾಪನಕ್ಕಾಗಿ ನೀವು ನಮೂದಿಸಿದ ವಿವರಗಳನ್ನು ಬಳಸಲು ನೀವು ಒಪ್ಪುತ್ತೀರಾ? "
        "ದಯವಿಟ್ಟು \u2018ಹೌದು\u2019 ಅಥವಾ \u2018ಇಲ್ಲ\u2019 ಎಂದು ಹೇಳಿ."
    ),
    Language.HINGLISH: (
        "Kya aap sahmat hain ki aapki di hui details is demo loan application ke "
        "evaluation ke liye use ki jaayein? Kripya \u2018haan\u2019 ya \u2018nahin\u2019 boliye."
    ),
}

SCRIPT_VERSION = f"consent-1.0.0+{sha256_hex({k.value: v for k, v in PROMPTS.items()})[:12]}"


def get_script(language: Language) -> ConsentScript:
    return ConsentScript(
        language=language,
        script_version=SCRIPT_VERSION,
        prompt_text=PROMPTS[language],
        max_attempts=ConsentResult.MAX_ATTEMPTS,
    )
