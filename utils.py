from tenacity import (
    retry,
    wait_random_exponential,
    retry_if_exception_type,
)

import json
import logging
import os
from multiprocessing.dummy import Pool as ThreadPool

import requests
from requests.exceptions import ConnectionError
from tqdm import tqdm


def _normalize_base_url(base_url):
    return base_url.rstrip("/")


def get_base_url():
    return _normalize_base_url(
        os.getenv("OPENAI_BASE_URL")
        or os.getenv("OLLAMA_BASE_URL")
        or "http://127.0.0.1:11434/v1"
    )


def get_default_api_key():
    return os.getenv("OPENAI_API_KEY") or os.getenv("OLLAMA_API_KEY") or "ollama"


def get_primary_model_name():
    return os.getenv("LLM_PRIMARY_MODEL") or os.getenv("LLM_MODEL") or "qwen3.5"


def get_secondary_model_name():
    return (
        os.getenv("LLM_SECONDARY_MODEL")
        or os.getenv("LLM_FALLBACK_MODEL")
        or get_primary_model_name()
    )


class RateLimitReached(Exception):
    pass


class OfficialError(Exception):
    pass


class RecoverableError(Exception):
    pass


class KeysBusyError(Exception):
    pass


class OpenAICompatibleChatWrapper:
    def __init__(self, api_key="", model=None, base_url=None, proxies=None) -> None:
        self.base_url = _normalize_base_url(base_url or get_base_url())
        self.url = f"{self.base_url}/chat/completions"
        self.model = model or get_primary_model_name()
        self.header = {
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(api_key or get_default_api_key()),
        }
        self.proxies = proxies

    def _post(self, query):
        if self.proxies:
            response = requests.post(
                self.url,
                headers=self.header,
                json=query,
                proxies=self.proxies,
            )
        else:
            response = requests.post(
                self.url,
                headers=self.header,
                json=query,
            )
        response.raise_for_status()
        return response.json()

    @retry(
        wait=wait_random_exponential(min=1, max=60),
        retry=retry_if_exception_type(
            (RateLimitReached, RecoverableError, OfficialError, ConnectionError)
        ),
    )
    def call(self, messages, **kwargs):
        query = {
            "model": self.model,
            "messages": messages,
        }
        query.update(kwargs)

        try:
            response = self._post(query)
        except requests.HTTPError as exc:
            raise OfficialError(str(exc)) from exc
        except requests.RequestException as exc:
            raise ConnectionError(str(exc)) from exc

        error = response.get("error")
        if error:
            message = error.get("message", str(error))
            if "Rate limit reached" in message:
                raise RateLimitReached()
            if message == "The server had an error while processing your request. Sorry about that!":
                raise RecoverableError(message)
            raise OfficialError(message)

        if "choices" in response:
            return response

        raise Exception("Unknown error occured. Json: {}".format(response))


class ChatGPTWrapper(OpenAICompatibleChatWrapper):
    def __init__(self, api_key="", model=None, base_url=None, proxies=None) -> None:
        super().__init__(
            api_key=api_key,
            model=model or get_primary_model_name(),
            base_url=base_url,
            proxies=proxies,
        )


class DavinciWrapper:
    def __init__(self, api_key="", model=None, base_url=None) -> None:
        self.base_url = _normalize_base_url(base_url or get_base_url())
        self.url = f"{self.base_url}/completions"
        self.model = model or os.getenv("LLM_COMPLETION_MODEL") or get_primary_model_name()
        self.header = {
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(api_key or get_default_api_key()),
        }

    @retry(
        wait=wait_random_exponential(min=1, max=60),
        retry=retry_if_exception_type(
            (RateLimitReached, RecoverableError, OfficialError, ConnectionError)
        ),
    )
    def call(self, messages, **kwargs):
        prompt = ""
        for message in messages:
            prompt += message["role"] + ": " + message["content"] + "\n"

        query = {
            "model": self.model,
            "prompt": prompt,
        }
        query.update(kwargs)

        try:
            response = requests.post(self.url, headers=self.header, json=query)
            response.raise_for_status()
            response = response.json()
        except requests.HTTPError as exc:
            raise OfficialError(str(exc)) from exc
        except requests.RequestException as exc:
            raise ConnectionError(str(exc)) from exc

        error = response.get("error")
        if error:
            message = error.get("message", str(error))
            if "Rate limit reached" in message:
                raise RateLimitReached()
            if message == "The server had an error while processing your request. Sorry about that!":
                raise RecoverableError(message)
            raise OfficialError(message)

        if "choices" in response:
            return response

        raise Exception("Unknown error occured. Json: {}".format(response))


class GPT4Wrapper(OpenAICompatibleChatWrapper):
    def __init__(self, api_key="", model=None, base_url=None, proxies=None) -> None:
        super().__init__(
            api_key=api_key,
            model=model or get_secondary_model_name(),
            base_url=base_url,
            proxies=proxies,
        )


def create_chat_wrapper(model_name, api_key="", base_url=None, proxies=None):
    return OpenAICompatibleChatWrapper(
        api_key=api_key,
        model=model_name,
        base_url=base_url,
        proxies=proxies,
    )
