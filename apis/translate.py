from apis.api import API
# from api import API
import os

class Translate(API):
    
    description = 'Translate the text to the target language.'
    input_parameters = {
        "src": {"type": "str", "description": "The text to be translated."},
        "src_lang": {"type": "str", "description": "[Optional] The source language to translate from. Default is auto."},
        "tgt_lang": {"type": "str", "description": "[Optional] The target language to translate to. Default is english/en."},
    }
    output_parameters = {
        "translated_text": {"type": "str", "description": "The translated text."},
    }

    LANGUAGE_ALIASES = {
        "english": "en",
        "en": "en",
        "french": "fr",
        "fr": "fr",
        "spanish": "es",
        "es": "es",
        "urdu": "ur",
        "ur": "ur",
    }

    OFFLINE_TRANSLATIONS = {
        ("hello", "fr"): "Bonjour",
        ("hello", "es"): "Hola",
        ("hello, how are you?", "fr"): "Bonjour comment allez-vous?",
        ("the quick brown fox jumps over the lazy dog.", "es"): "El veloz zorro marrón salta sobre el perro perezoso.",
        ("drink water and rest", "ur"): "پانی پئیں اور آرام کریں",
        ("hello world", "ur"): "ہیلو ورلڈ",
    }
    
    def __init__(self, init_database=None) -> None:
        if init_database != None:
            self.database = init_database
        else:
            self.database = {}
        self.translator = None
        self.LANGUAGES = {}
        try:
            import googletrans
            from googletrans import Translator
        except ImportError:
            self._import_error = (
                "Optional dependency 'googletrans' is not installed. "
                "Install it manually if you need the Translate API."
            )
        else:
            self._import_error = None
            self.translator = Translator()
            self.LANGUAGES = googletrans.LANGUAGES

    def call(self, src:str, **kwargs) -> dict:
        """
        Calls the API with the given parameters.

        Parameters:
        - src (str): the text to be translated.
        - src_lang (str): the source language to translate from.
        - tgt_lang (str): the target language to translate to.

        Returns:
        - response (dict): the response from the API call.
        """
        # cancel proxy and backup proxy
        proxy = os.environ.get('ALL_PROXY')
        os.environ['ALL_PROXY'] = ''

        def restore_proxy():
            if proxy is None:
                os.environ.pop('ALL_PROXY', None)
            else:
                os.environ['ALL_PROXY'] = proxy

        input_parameters = {
            'src': src,
            **kwargs
        }
        try:
            translated_text = self.translate(src, **kwargs)
        except Exception as e:
            exception = str(e)
            restore_proxy()
            return {
                'api_name': self.__class__.__name__,
                'input': input_parameters,
                'output': None,
                'exception': exception,
            }
        restore_proxy()
        return {
            'api_name': self.__class__.__name__,
            'input': input_parameters,
            'output': translated_text,
            'exception': None,
        }

       
    def translate(self, text: str, **kwargs) -> str:
        """
        Translates the text to the target language.

        Parameters:
        - text (str): the text to be translated.
        - target_language (str): the target language to translate to.

        Returns:
        - translated_text (str): the translated text.
        """
        
        if 'src_lang' in kwargs:
            src_lang = kwargs['src_lang']
            src_lang = src_lang.lower()
        else:
            src_lang = None
        if 'tgt_lang' in kwargs:
            tgt_lang = kwargs['tgt_lang']
            tgt_lang = tgt_lang.lower()
        else:
            tgt_lang = None
        
        def detect_language(lang):
            if lang == None:
                return "en"
            lang = lang.strip().lower()
            if lang in self.LANGUAGE_ALIASES:
                return self.LANGUAGE_ALIASES[lang]
            if not self.LANGUAGES:
                raise Exception('Language not supported by offline Translate API.')
            if "chinese" in lang:
                if "traditional" in lang:
                    return "zh-tw"
                else:
                    return "zh-cn"
            for key in self.LANGUAGES:
                if key == lang:
                    return key
                elif self.LANGUAGES[key] in lang:
                    return key
            
            raise Exception('Language not supported.')
                
        if src_lang != None:
            src_lang = detect_language(src_lang)
        tgt_lang = detect_language(tgt_lang)

        offline_key = (text.strip().lower(), tgt_lang)
        if offline_key in self.OFFLINE_TRANSLATIONS:
            return self.OFFLINE_TRANSLATIONS[offline_key]

        # Offline-only for the reliability study: a live googletrans call would make runs non-reproducible.
        raise Exception('Translation not available offline for this text.')
    
    def check_api_call_correctness(self, response, groundtruth) -> bool:
        """
        Checks the correctness of the API call.

        Parameters:
        - response (dict): the response from the API call.
        - groundtruth (dict): the groundtruth of the API call.

        Returns:
        - correctness (bool): whether the API call is correct.
        """
        if response['api_name'] != groundtruth['api_name']:
            return False
        if response['input']['src'] != groundtruth['input']['src']:
            return False
        if response['output'] != groundtruth['output']:
            return False
        if response['exception'] != groundtruth['exception']:
            return False
        return True
    
