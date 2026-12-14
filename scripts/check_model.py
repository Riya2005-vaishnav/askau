"""Check the AI model connection, using the sandbox's SSO sign-in.

    aws sso login --profile team       # first, in the same terminal (session lasts up to 8 hours)
    python -m scripts.check_model      # checks sign-in, lists usable models, runs one test answer

It prints which Bedrock models and inference profiles your team account can see, so you can
copy an ID into BEDROCK_MODEL_ID in .env.
"""
import json
import os
import sys

from api.engine import config, llm


def check_bedrock() -> bool:
    import boto3
    from botocore.exceptions import NoCredentialsError, ProfileNotFound, SSOTokenLoadError, TokenRetrievalError

    profile = os.environ.get("AWS_PROFILE") or None
    try:
        session = boto3.Session(profile_name=profile, region_name=config.AWS_REGION)
        ident = session.client("sts").get_caller_identity()
    except ProfileNotFound:
        print(f"AWS profile '{profile}' not found. Run 'aws configure sso' (see the participant guide, "
              f"section 3.2) and name the profile '{profile}', or change AWS_PROFILE in .env.")
        return False
    except (SSOTokenLoadError, TokenRetrievalError, NoCredentialsError):
        print(f"Not signed in. Run:  aws sso login --profile {profile}   then try again.")
        return False
    except Exception as exc:
        print(f"Sign-in check failed: {type(exc).__name__}: {exc}")
        return False
    print(f"Signed in OK: account {ident['Account']}, role {ident['Arn'].split('/')[1]}, region {config.AWS_REGION}")

    bedrock = session.client("bedrock")
    try:
        models = bedrock.list_foundation_models(byOutputModality="TEXT")["modelSummaries"]
        on_demand = sorted(m["modelId"] for m in models if "ON_DEMAND" in m.get("inferenceTypesSupported", []))
        print("\nText models callable directly (on-demand):\n  " + ("\n  ".join(on_demand) or "none"))
    except Exception as exc:
        print(f"Could not list models ({type(exc).__name__}: {exc})")
    try:
        profiles = bedrock.list_inference_profiles()["inferenceProfileSummaries"]
        ids = sorted(p["inferenceProfileId"] for p in profiles)
        print("\nInference profiles (IDs like apac.xxx):\n  " + ("\n  ".join(ids) or "none"))
    except Exception as exc:
        print(f"Could not list inference profiles ({type(exc).__name__})")
    print("\nTip: a cheap, fast model is best (a Claude Haiku or Amazon Nova Lite/Micro). Listed does not always "
          "mean enabled; if a call says access is denied, raise a request with the organisers (guide, section 8).")
    return True


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(f"LLM_PROVIDER={config.LLM_PROVIDER}  BEDROCK_MODEL_ID={config.BEDROCK_MODEL_ID or '(not set)'}")
    if config.LLM_PROVIDER == "none":
        print("LLM_PROVIDER is 'none'. Set LLM_PROVIDER=bedrock in .env first.")
        return
    if config.LLM_PROVIDER == "ollama":
        import requests
        try:
            tags = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5).json()["models"]
        except Exception:
            print("Ollama is not running. Start the Ollama app (or run 'ollama serve') and try again.")
            return
        names = [m["name"] for m in tags]
        print("Ollama models on this laptop:", ", ".join(names) or "none")
        if config.OLLAMA_MODEL not in names:
            print(f"Model {config.OLLAMA_MODEL} is not downloaded. Run:  ollama pull {config.OLLAMA_MODEL}")
            return
    if config.LLM_PROVIDER == "bedrock":
        if not check_bedrock():
            return
        if not config.BEDROCK_MODEL_ID:
            print("\nNow copy one model or profile ID from above into BEDROCK_MODEL_ID in .env and run this again.")
            return

    print(f"\nTest call to {llm.model_name()} ...")
    try:
        out = llm.generate('Reply with JSON {"ok": true, "lang": "<language of the message>"}', "Namaste, kaise ho?", 50)
    except Exception as exc:
        print(f"Model call failed: {exc}\nIf it mentions on-demand throughput or an inference profile, use the apac. "
              "profile ID instead. If it says access denied, ask the organisers to enable the model.")
        return
    print("Model replied:", out["text"][:200], f"| tokens in/out: {out['input_tokens']}/{out['output_tokens']}")

    from api.engine import answer_question
    r = answer_question("check", "What documents do I need to open a savings account?")
    print("\nEnd-to-end:", json.dumps({k: r[k] for k in ("status", "badge", "answer", "sources")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
