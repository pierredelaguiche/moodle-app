class KPipeline:
    def __init__(self, lang_code="a", repo_id=None):
        self.lang_code = lang_code

    def __call__(self, text, voice="af_heart", speed=1.0):
        yield text, "", [0.0, 0.25, -0.25] * 800
