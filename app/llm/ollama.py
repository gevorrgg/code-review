"""
@brief Ollama: free, open-weight models running locally. No API key and no usage costs.
"""
import ollama
from pydantic import ValidationError

from app.llm.base import LanguageModelUnavailableError, StructuredOutput


class OllamaLanguageModel:
    """
    @brief LanguageModel backed by a local Ollama server.

    The answer is constrained to the schema with Ollama's structured outputs
    (the JSON schema is passed as `format`) and then validated with Pydantic.

    @note The model must be downloaded once: `ollama pull <model>`.
    @warning Small local models review code noticeably worse than Claude.
    """

    def __init__(self, client: ollama.AsyncClient, model_id: str) -> None:
        """
        @param client Ollama client pointing at the server, e.g. http://localhost:11434.
        @param model_id Ollama model tag, e.g. "qwen3:8b".
        """
        self._client = client
        self._model_id = model_id
        self.name = f"ollama/{model_id}"

    async def generate_structured_output(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: type[StructuredOutput],
    ) -> StructuredOutput:
        """
        @brief Asks the local model for an answer constrained to output_schema.
        @throws LanguageModelUnavailableError When Ollama is not running, the model is not
                downloaded, or the answer does not match the schema.
        """
        try:
            response = await self._client.chat(
                model=self._model_id,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                format=output_schema.model_json_schema(),
                options={"temperature": 0},
            )
        except ollama.ResponseError as error:
            raise LanguageModelUnavailableError(
                f"Ollama rejected the request ({error.error}). "
                f"Is the model downloaded? Run: ollama pull {self._model_id}"
            ) from error
        except (ConnectionError, ollama.RequestError) as error:
            raise LanguageModelUnavailableError(
                f"Cannot reach Ollama: {error}. Start it with `ollama serve`."
            ) from error

        return parse_answer(response.message.content, output_schema)


def parse_answer(answer_text: str | None, output_schema: type[StructuredOutput]) -> StructuredOutput:
    """
    @brief Validates the model's JSON answer against the schema.
    @throws LanguageModelUnavailableError When the answer is empty or does not match the schema.
    """
    if not answer_text:
        raise LanguageModelUnavailableError("Ollama returned an empty answer.")
    try:
        return output_schema.model_validate_json(answer_text)
    except ValidationError as error:
        raise LanguageModelUnavailableError(
            f"Ollama's answer does not match the expected format: {error}"
        ) from error
