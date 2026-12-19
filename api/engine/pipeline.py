"""answer_question(session_id, message) -> dict.   The one function Person B calls.

Steps: 1 Protect -> 2 Understand -> 3 Retrieve -> 4 Answer -> 5 Verify.  See docs/CONTRACT.md
for the JSON shape. The function is synchronous; FastAPI runs a plain `def` endpoint in a
thread pool, so many users can be served at once.
"""
import hashlib
import json
import re
import time
import traceback

from . import answer as answer_mod
from . import cache, config, fees, intent, language, llm, memory, rates, retrieve, safety
from .db import connect

# ---------------------------------------------------------------- fixed texts per language
TEXT = {
    "not_found": {
        "en": "I couldn't find a reliable answer to that on AU Bank's official pages, so I won't guess. "
              "Please check the official page below or contact AU customer care.",
        "hinglish": "Mujhe iska pakka jawab AU Bank ke official pages par nahi mila, isliye main andaza nahi lagaunga. "
                    "Neeche diya official page dekhiye ya AU customer care se sampark kariye.",
        "hi": "मुझे इसका भरोसेमंद जवाब AU Bank के आधिकारिक पेजों पर नहीं मिला, इसलिए मैं अनुमान नहीं लगाऊँगा। "
              "कृपया नीचे दिया आधिकारिक पेज देखें या AU ग्राहक सेवा से संपर्क करें।",
    },
    "secure_channel": {
        "en": "I can't see or access any account details here, and I never need your PIN, OTP or password. "
              "For your balance, statement or transactions, please use AU's secure channels: the AU 0101 app, "
              "net banking, or customer care. The official guide is linked below.",
        "hinglish": "Main yahan aapke account ki details nahi dekh sakta, aur mujhe aapka PIN, OTP ya password kabhi nahi chahiye. "
                    "Balance, statement ya transactions ke liye AU ke secure channel use kariye: AU 0101 app, net banking "
                    "ya customer care. Official guide neeche hai.",
        "hi": "मैं यहाँ आपके खाते की जानकारी नहीं देख सकता, और मुझे आपका PIN, OTP या पासवर्ड कभी नहीं चाहिए। "
              "बैलेंस, स्टेटमेंट या लेनदेन के लिए AU के सुरक्षित चैनल इस्तेमाल करें: AU 0101 ऐप, नेट बैंकिंग या ग्राहक सेवा। "
              "आधिकारिक गाइड नीचे है।",
    },
    "urgent": {
        "en": "This sounds urgent. If your card is lost or you see a transaction you didn't make, block the card "
              "right away in the AU 0101 app or call AU customer care, and report the fraud. Official steps are below. "
              "Never share your OTP, PIN or CVV with anyone, including callers who say they are from the bank.",
        "hinglish": "Yeh urgent lagta hai. Agar card kho gaya hai ya koi transaction aapne nahi kiya, to turant AU 0101 app "
                    "se card block kariye ya AU customer care ko call kariye aur fraud report kariye. Official steps neeche hain. "
                    "Apna OTP, PIN ya CVV kisi ko mat batayiye, bank ke naam se call karne wale ko bhi nahi.",
        "hi": "यह ज़रूरी लगता है। अगर कार्ड खो गया है या कोई लेनदेन आपने नहीं किया, तो तुरंत AU 0101 ऐप से कार्ड ब्लॉक करें "
              "या AU ग्राहक सेवा को कॉल करें और धोखाधड़ी की रिपोर्ट करें। आधिकारिक कदम नीचे हैं। "
              "अपना OTP, PIN या CVV किसी को न बताएँ।",
    },
    "human": {
        "en": "This needs a person from AU Bank. Please contact AU customer care using the official page below.",
        "hinglish": "Iske liye AU Bank ke kisi vyakti se baat karni hogi. Neeche diye official page se AU customer care se sampark kariye.",
        "hi": "इसके लिए AU Bank के किसी व्यक्ति से बात करनी होगी। कृपया नीचे दिए आधिकारिक पेज से AU ग्राहक सेवा से संपर्क करें।",
    },
    "blocked": {
        "en": "I can't do that. I can only answer questions about AU Bank's products and services using its official "
              "website. What would you like to know?",
        "hinglish": "Main yeh nahi kar sakta. Main sirf AU Bank ke products aur services ke baare mein official website se "
                    "jawab de sakta hoon. Aap kya jaanna chahenge?",
        "hi": "मैं यह नहीं कर सकता। मैं सिर्फ AU Bank के उत्पादों और सेवाओं के बारे में आधिकारिक वेबसाइट से जवाब दे सकता हूँ।",
    },
    "credential_warning": {
        "en": "For your safety I hid the sensitive number you typed. Never share your PIN, OTP, CVV, password or full card number in chat.",
        "hinglish": "Aapki suraksha ke liye maine aapka sensitive number chhupa diya. Chat mein kabhi PIN, OTP, CVV, password ya poora card number mat likhiye.",
        "hi": "आपकी सुरक्षा के लिए मैंने संवेदनशील नंबर छिपा दिया। चैट में कभी PIN, OTP, CVV, पासवर्ड या पूरा कार्ड नंबर न लिखें।",
    },
    "greeting": {
        "en": "Hello! I'm AskAU. I answer questions using AU Bank's official website and show you the source. What would you like to know?",
        "hinglish": "Namaste! Main AskAU hoon. Main AU Bank ki official website se jawab deta hoon aur source bhi dikhata hoon. Aap kya jaanna chahenge?",
        "hi": "नमस्ते! मैं AskAU हूँ। मैं AU Bank की आधिकारिक वेबसाइट से जवाब देता हूँ और स्रोत भी दिखाता हूँ।",
    },
    "conflict": {
        "en": "AU's published sources disagree on this charge, so I won't quote a number. Please check the official charges page or contact customer care.",
        "hinglish": "Is charge par AU ke official sources alag-alag baat keh rahe hain, isliye main koi number nahi bataunga. Official charges page dekhiye ya customer care se poochiye.",
        "hi": "इस शुल्क पर AU के आधिकारिक स्रोत अलग-अलग जानकारी देते हैं, इसलिए मैं कोई संख्या नहीं बताऊँगा। कृपया आधिकारिक पेज देखें।",
    },
    "error": {
        "en": "Sorry, something went wrong on our side. Please try again, or visit AU Bank's support page.",
        "hinglish": "Maaf kijiye, hamari taraf kuch gadbad hui. Dobara try kariye ya AU Bank ka support page dekhiye.",
        "hi": "क्षमा करें, हमारी ओर से कुछ गड़बड़ हुई। कृपया फिर से कोशिश करें।",
    },
}

SUGGESTED = {
    "en": ["What documents do I need to open a savings account?", "What are the FD interest rates?",
           "What is a zero balance account?"],
    "hinglish": ["Savings account kholne ke liye kya chahiye?", "FD par kitna byaj milta hai?",
                 "Video KYC kya hai?"],
    "hi": ["बचत खाता खोलने के लिए क्या चाहिए?", "FD पर कितना ब्याज मिलता है?", "वीडियो KYC क्या है?"],
}


# Words that may surround a secret without being a real question ("my otp is 12345").
_SECRET_FILLER = {
    "my", "mera", "meri", "mere", "is", "are", "was", "hai", "hain", "the", "a", "an", "this", "it", "its",
    "here", "ye", "yeh", "number", "no", "code", "otp", "pin", "cvv", "password", "passcode", "pass",
    "card", "atm", "upi", "mpin", "expiry", "secret", "ka", "ki", "ke", "me", "mein", "se", "aur", "and",
    "मेरा", "मेरी", "मेरे", "है", "हैं", "ओटीपी", "पिन", "पासवर्ड", "नंबर", "कार्ड", "का", "की", "के",
}


def _only_a_secret(masked: str) -> bool:
    """True when nothing is left in the message except the hidden secret and filler words."""
    rest = re.sub(r"\[[A-Za-z_]+\]", " ", masked)           # remove [HIDDEN], [CARD] ...
    words = re.findall(r"[A-Za-z]+|[ऀ-ॿ]+", rest.lower())
    return all(w in _SECRET_FILLER for w in words)


# "I am unable to complete...", "stuck", "not working": the customer needs a person, not an AI answer.
_HELP_RX = re.compile(r"\b(unable to|not able to|can'?t (complete|finish|proceed|log ?in)|cannot (complete|finish|proceed)"
                      r"|stuck|not working|getting an? error|keeps? failing|nahi ho (raha|pa raha|rahi))\b", re.I)


def _match_product(query: str, passages: list[dict]) -> list[dict]:
    """A Fixed Deposit question must not be answered from the Recurring Deposit page (and the reverse).
    The number check cannot catch this, because the numbers are real, just for the wrong product."""
    q = query.lower()
    def label(p):
        return f"{p.get('title') or ''} {p.get('url') or ''}".lower()
    keep = passages
    if "fixed deposit" in q and "recurring" not in q:
        keep = [p for p in passages if "recurring" not in label(p)]
    elif "recurring" in q and "fixed deposit" not in q and "fixed-deposit" not in q:
        keep = [p for p in passages if "fixed deposit" not in label(p) and "fixed-deposit" not in label(p)]
    return keep or passages


def _link(key: str) -> dict:
    return dict(config.OFFICIAL_LINKS[key])


def _response(session_id, status, answer, lang, intent_name, t0, sources=None, badge=None,
              followups=None, warning=None, debug=None) -> dict:
    return {
        "session_id": session_id,
        "status": status,                 # answered | not_found | secure_channel | human_handoff | blocked | error
        "answer": answer,
        "sources": sources or [],         # [{"title", "url"}]
        "badge": badge,                   # verified_from_source | fee_record | extract_only | None
        "language": lang,                 # en | hinglish | hi
        "intent": intent_name,
        "suggested_followups": followups or [],
        "warning": warning,
        "latency_ms": int((time.time() - t0) * 1000),
        "debug": debug or {},
    }


def _related_questions(passages: list[dict], used_urls: set, lang: str) -> list[str]:
    """Follow-up suggestions: titles of the bank's own FAQ pages that came up in the search but
    were not used in the answer. Real questions the site answers, and free (no model call)."""
    if lang != "en":
        return SUGGESTED[lang][:2]
    out = []
    for p in passages:
        title = (p.get("title") or "").strip()
        if title.endswith("?") and p["url"] not in used_urls and title not in out:
            out.append(title)
    return out[:2] or SUGGESTED[lang][:2]


def _log(resp: dict, masked: str, debug: dict, usage: dict) -> None:
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO query_logs (session_hash, masked_question, search_query, language, intent,
                           status, top_similarity, latency_ms, sources, model, input_tokens, output_tokens)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (hashlib.sha256(resp["session_id"].encode()).hexdigest()[:16], masked[:1000],
                         debug.get("search_query"), resp["language"], resp["intent"], resp["status"],
                         debug.get("top_similarity"), resp["latency_ms"],
                         json.dumps([s["url"] for s in resp["sources"]]),
                         llm.model_name() if usage else None,
                         usage.get("input_tokens"), usage.get("output_tokens")))
    except Exception:
        traceback.print_exc()  # logging must never break answering


def answer_question(session_id: str, message: str) -> dict:
    t0 = time.time()
    session_id = (session_id or "anonymous")[:100]
    message = (message or "").strip()[:config.MAX_QUESTION_CHARS]
    usage_total = {"input_tokens": 0, "output_tokens": 0}
    debug: dict = {}
    lang = "en"
    intent_name = "info"
    try:
        # ---- 1. Protect
        masked, found_types = safety.mask_sensitive(message)
        lang = language.detect_language(masked)
        warning = TEXT["credential_warning"][lang] if safety.shared_credentials(found_types) else None
        if found_types:
            debug["masked"] = found_types
        if not masked:
            return _response(session_id, "not_found", TEXT["greeting"][lang], lang, "empty", t0,
                             followups=SUGGESTED[lang])
        # Only a PIN/OTP/password was typed, no question: warn and stop. (Searching "otp" gave a wrong answer.)
        if warning and _only_a_secret(masked):
            resp = _response(session_id, "answered", warning, lang, "credential_only", t0,
                             followups=SUGGESTED[lang], debug=debug)
            _log(resp, masked, debug, {})
            return resp
        if safety.detect_injection(masked):
            resp = _response(session_id, "blocked", TEXT["blocked"][lang], lang, "injection", t0,
                             followups=SUGGESTED[lang], warning=warning)
            _log(resp, masked, debug, {})
            return resp

        # ---- 2. Understand
        history = memory.get_history(session_id)
        normalised = language.normalise(masked)
        intent_name = intent.classify(masked + " || " + normalised)
        # A short follow-up to a fee question ("And for a student?") is still a fee question.
        if (intent_name == "info" and history and history[-1].get("intent") == "fee"
                and language.looks_like_followup(masked)):
            intent_name = "fee"
        if intent_name == "info" and _HELP_RX.search(masked):
            intent_name = "human"          # stuck in a process -> official support channel
        debug["normalised"] = normalised

        if intent_name == "greeting":
            return _response(session_id, "answered", TEXT["greeting"][lang], lang, intent_name, t0,
                             followups=SUGGESTED[lang])

        if intent_name == "secure_channel":
            words = normalised.lower()
            link = _link("transactions") if ("transaction" in words or "statement" in words) else _link("balance")
            resp = _response(session_id, "secure_channel", TEXT["secure_channel"][lang], lang, intent_name, t0,
                             sources=[link, _link("contact")], warning=warning)
            memory.add_turn(session_id, masked, resp["answer"], intent=intent_name)
            _log(resp, masked, debug, {})
            return resp

        if intent_name == "human":
            urgent = intent.is_urgent(masked + " " + normalised)
            sources = [_link("block_card"), _link("fraud"), _link("contact")] if urgent else [_link("contact")]
            resp = _response(session_id, "human_handoff", TEXT["urgent" if urgent else "human"][lang], lang,
                             "urgent" if urgent else intent_name, t0, sources=sources, warning=warning)
            memory.add_turn(session_id, masked, resp["answer"], intent=intent_name)
            _log(resp, masked, debug, {})
            return resp

        # "Where can I find the schedule of charges?" -> link to the retail charges page, not a guess.
        link = rates.charges_link_answer(normalised, lang)
        if link:
            resp = _response(session_id, "answered", link["answer"], lang, intent_name, t0,
                             sources=[link["source"]], badge="verified_from_source",
                             followups=SUGGESTED[lang], warning=warning, debug=debug)
            memory.add_turn(session_id, masked, resp["answer"], normalised, intent=intent_name)
            _log(resp, masked, debug, {})
            return resp

        # FD interest rates: copy the rows from the saved rate page with code. The small model
        # misreads tables, and this answer is exact and instant. Falls through if the page is missing.
        rate_follow = (bool(history) and history[-1].get("intent") == "fd_rates"
                       and language.looks_like_followup(masked) and rates.is_rate_followup(normalised))
        if rates.is_fd_rate_question(normalised) or rate_follow:
            fd = rates.fd_rate_answer(normalised, lang)
            if fd:
                debug["rates"] = "fd table"
                resp = _response(session_id, "answered", fd["answer"], lang, intent_name, t0,
                                 sources=[fd["source"]], badge="verified_from_source",
                                 followups=fd["followups"], warning=warning, debug=debug)
                memory.add_turn(session_id, masked, resp["answer"], normalised, intent="fd_rates")
                _log(resp, masked, debug, {})
                return resp

        # Same question asked recently (and not a follow-up)? Answer instantly from the cache.
        if not (history and language.looks_like_followup(masked)):
            hit = cache.get(normalised, lang)
            if hit:
                hit.update(session_id=session_id, warning=warning, latency_ms=int((time.time() - t0) * 1000))
                hit["debug"] = {**hit.get("debug", {}), "cached": True}
                memory.add_turn(session_id, masked, hit["answer"], hit["debug"].get("search_query", normalised),
                                intent=intent_name)
                _log(hit, masked, hit["debug"], {})
                return hit

        # Search query: standalone English. Model rewrite when available and useful, rules otherwise.
        search_query = normalised
        # Only a real follow-up ("and for a student?") uses the conversation. A new, complete question
        # skips it: shorter prompts (faster on a laptop) and no mix-ups with the earlier topic.
        is_followup = bool(history) and language.looks_like_followup(masked)
        context = history if is_followup else []
        # Hindi/Hinglish: when the word rules already found banking words, search with them directly.
        # The small local model rewrites Hinglish badly and finds the wrong page.
        if llm.enabled() and (is_followup or (lang != "en" and not language.has_banking_word(normalised))):
            t_step = time.time()
            rewritten, usage = answer_mod.rewrite_query(masked, context)
            debug.setdefault("timing_ms", {})["rewrite"] = int((time.time() - t_step) * 1000)
            for k in usage_total:
                usage_total[k] += usage.get(k, 0) if usage else 0
            if rewritten:
                search_query = rewritten
        elif is_followup:
            search_query = f"{history[-1]['search_query']} {normalised}".strip()
        debug["search_query"] = search_query

        # Fees come from the verified table first.
        if intent_name == "fee":
            match = fees.lookup(search_query + " " + normalised, focus=masked + " " + normalised)
            if match:
                rec = match["records"][0]
                src = [{"title": rec["source_title"] or "AU Bank - schedule of charges", "url": rec["source_url"]}]
                if match["conflict"]:
                    resp = _response(session_id, "not_found", TEXT["conflict"][lang], lang, intent_name, t0,
                                     sources=src + [_link("contact")], badge="conflict", debug=debug)
                else:
                    resp = _response(session_id, "answered", fees.format_answer(rec, lang), lang, intent_name, t0,
                                     sources=src, badge="fee_record", debug=debug, warning=warning)
                memory.add_turn(session_id, masked, resp["answer"], search_query, intent=intent_name)
                _log(resp, masked, debug, {})
                return resp

        # ---- 3. Retrieve
        found = retrieve.search(search_query)
        passages = _match_product(search_query, found["passages"])
        debug["top_similarity"] = round(found["top_similarity"], 4)
        debug["retrieved"] = [p["url"] for p in passages]

        def _not_found(reason: str) -> dict:
            debug["reason"] = reason
            near = passages[0] if passages and found["top_similarity"] >= config.MIN_SIMILARITY - 0.03 else None
            src = ([{"title": near["title"], "url": near["url"]}] if near else []) + [_link("contact")]
            r = _response(session_id, "not_found", TEXT["not_found"][lang], lang, intent_name, t0,
                          sources=src, followups=SUGGESTED[lang], warning=warning, debug=debug)
            memory.add_turn(session_id, masked, r["answer"], search_query, intent=intent_name)
            _log(r, masked, debug, usage_total)
            return r

        if not passages or found["top_similarity"] < config.MIN_SIMILARITY:
            return _not_found("weak match")
        # Borderline match and nothing banking-related in the question ("who will win the match?"):
        # decline instead of letting the model stretch an unrelated page into an answer.
        if (found["top_similarity"] < config.DOMAIN_CHECK_BELOW
                and not language.has_banking_word(f"{search_query} {normalised}")):
            return _not_found("not a banking question")

        # ---- 4. Answer
        t_step = time.time()
        # The small local model writes poor Hindi and mixes scripts in Hinglish. Until a stronger model
        # (Bedrock) is switched on, answer Hindi and Hinglish questions in English from the same passages.
        gen_lang = "en" if (lang in ("hi", "hinglish") and config.LLM_PROVIDER == "ollama") else lang
        result = answer_mod.generate_answer(search_query if gen_lang != lang else masked, passages, context,
                                            gen_lang, search_query)
        if gen_lang != lang and result.get("answer"):
            note = {"hi": "(उत्तर अंग्रेज़ी में है)", "hinglish": "(Jawab English mein hai)"}[lang]
            result["answer"] = note + "\n" + result["answer"]
        debug.setdefault("timing_ms", {})["answer"] = int((time.time() - t_step) * 1000)
        for k in usage_total:
            usage_total[k] += (result.get("usage") or {}).get(k, 0)

        # ---- 5. Verify
        ok, reason = answer_mod.verify(result, passages, masked)
        if not ok:
            return _not_found(reason)

        sources, seen = [], set()
        for i in result["citations"]:
            p = passages[i]
            if p["url"] not in seen:
                seen.add(p["url"])
                sources.append({"title": p["title"], "url": p["url"]})
        badge = "verified_from_source" if result["mode"] == "llm" else "extract_only"
        resp = _response(session_id, "answered", result["answer"], lang, intent_name, t0, sources=sources,
                         badge=badge, followups=_related_questions(passages, seen, lang), warning=warning,
                         debug=debug)
        memory.add_turn(session_id, masked, resp["answer"], search_query, intent=intent_name)
        if not context and result["mode"] == "llm":
            cache.put(normalised, lang, resp)
        _log(resp, masked, debug, usage_total)
        return resp

    except Exception as exc:
        traceback.print_exc()
        debug["error"] = f"{type(exc).__name__}: {exc}"[:300]
        return _response(session_id, "error", TEXT["error"][lang], lang, intent_name, t0,
                         sources=[_link("support")], debug=debug)