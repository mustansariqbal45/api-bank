from apis.api import API
# from api import API

class Dictionary(API):
    description = 'This API searches the dictionary for a given keyword.'
    input_parameters = {
        "keyword": {'type': 'str', 'description': 'The keyword to search.'},
    }
    output_parameters = {
        "results": {'type': 'list', 'description': 'The list of results. Format be like [{"partOfSpeech": "xxx", "definitions": [{"definition": "xxx", "example": "xxx", "synonyms": ["xxx", "xxx"]}, ...]'},
    }
    
    OFFLINE_MEANINGS = {
        "algorithm": [
            {"partOfSpeech": "noun", "definitions": [
                {"definition": "A finite sequence of well-defined instructions for solving a problem or performing a computation."}]},
        ],
        "data": [
            {"partOfSpeech": "noun", "definitions": [
                {"definition": "Facts or information, especially when examined and used to find out things or to make decisions."}]},
        ],
    }

    def __init__(self, init_database=None) -> None:
        if init_database != None:
            self.database = init_database
        else:
            self.database = {}

    def call(self, keyword: str) -> dict:
        """
        Calls the API with the given parameters.

        Parameters:
        - keyword (str): the keyword to search.

        Returns:
        - response (dict): the response from the API call.
        """
        input_parameters = {
            'keyword': keyword,
        }
        try:
            results = self.search(keyword)
        except Exception as e:
            exception = str(e)
            return {
                'api_name': self.__class__.__name__,
                'input': input_parameters,
                'output': None,
                'exception': exception,
            }
        return {
            'api_name': self.__class__.__name__,
            'input': input_parameters,
            'output': results,
            'exception': None,
        }

    def search(self, keyword: str) -> list:
        """
        Search for a given keyword.

        Parameters:
        - keyword (str): the keyword to search.

        Returns:
        - results (dict): the results from the search.
        """
        keyword = keyword.replace('_', ' ').strip().lower()
        # Deterministic offline fixture (the live api.dictionaryapi.dev call made the pilot non-reproducible).
        # Unknown words fail the same way a dictionary miss does, with no network access.
        if keyword not in self.OFFLINE_MEANINGS:
            raise Exception("Failed.")
        return self.OFFLINE_MEANINGS[keyword]
        
    def check_api_call_correctness(self, response, groundtruth) -> bool:
        """
        Checks if the response from the API call is correct.

        Parameters:
        - response (dict): the response from the API call.
        - groundtruth (dict): the groundtruth response.

        Returns:
        - is_correct (bool): whether the response is correct.
        """
        if response['api_name'] != self.__class__.__name__:
            return False
        if response['output'] != groundtruth['output']:
            return False
        if response['exception'] != groundtruth['exception']:
            return False
        return True
