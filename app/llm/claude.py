"""
@brief Anthropic Claude (paid API; best evaluation quality).
"""
import anthropic

from app.llm.base import LanguageModelUnavailableError, StructuredOutput

## Beta that lets the API retry a refused request on another model within the same call.
SERVER_SIDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeLanguageModel:
    """
    @brief LanguageModel backed by the Claude API, using structured outputs.

    @note Credentials are resolved by the SDK: ANTHROPIC_API_KEY or an `ant auth login` profile.
    """

    def __init__(self, client: anthropic.AsyncAnthropic, model_id: str, effort: str) -> None:
        """
        @param client Anthropic client.
        @param model_id Claude model ID, e.g. "claude-opus-5-5".
        @param effort Reasoning effort: low, medium, high, xhigh or max.
        """
        self._client = client
        self._model_id = model_id
        self._effort = effort
        self.name = f"claude/{model_id}"

    async def generate_structured_output(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: type[StructuredOutput],
    ) -> StructuredOutput:
        """
        @brief Asks Claude for an answer constrained to output_schema.
        @throws LanguageModelUnavailableError On missing credentials, API errors, refusals
                or incomplete output.
        """
        self.ensure_credentials_are_configured()
        try:
            response = await self._client.beta.messages.parse(
                model=self._model_id,
                max_tokens=16000,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                output_format=output_schema,
                output_config={"effort": self._effort},
                betas=[SERVER_SIDE_FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            raise LanguageModelUnavailableError(f"Claude API request failed: {error}") from error

        if response.stop_reason == "refusal":
            raise LanguageModelUnavailableError("Claude declined the request.")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise LanguageModelUnavailableError("Claude did not return a complete answer.")
        return response.parsed_output

    def ensure_credentials_are_configured(self) -> None:
        """
        @brief Fails with a clear message when no Claude credentials were found.

        @throws LanguageModelUnavailableError When the client has no API key, auth token
                or credentials (for example from `ant auth login`).
        @note Without this check the SDK raises a TypeError at request time, which would
              surface as an unexplained 500 response.
        """
        client_has_credentials = any(
            [self._client.api_key, self._client.auth_token, self._client.credentials]
        )
        if not client_has_credentials:
            raise LanguageModelUnavailableError(
                "Claude credentials are not configured: run `ant auth login` or set ANTHROPIC_API_KEY."
            )
