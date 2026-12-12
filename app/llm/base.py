"""
@brief The interface every language model integration implements.
"""
from typing import Protocol, TypeVar

from pydantic import BaseModel

StructuredOutput = TypeVar("StructuredOutput", bound=BaseModel)


class LanguageModelUnavailableError(Exception):
    """
    @brief The language model could not produce a usable answer: it is unreachable, misconfigured,
           declined the request, or returned output that does not match the requested schema.
    """


class LanguageModel(Protocol):
    """
    @brief A language model that answers with JSON validated against a Pydantic schema.

    To add a new provider, implement this interface in a new module of app/llm and
    register it in app/llm/model.py.
    """

    ## Human-readable identifier stored with every evaluation, e.g. "claude/claude-opus-5-5".
    name: str

    async def generate_structured_output(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: type[StructuredOutput],
    ) -> StructuredOutput:
        """
        @brief Sends the prompts to the model and returns its answer parsed into output_schema.

        @param system_prompt Stable instructions for the model.
        @param user_prompt The request itself.
        @param output_schema Pydantic model describing the expected answer.
        @return The validated answer.
        @throws LanguageModelUnavailableError When no valid answer could be obtained.
        """
        ...
