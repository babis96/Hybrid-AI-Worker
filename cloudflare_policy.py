"""Reviewed text-only Workers AI rates, in neurons per million tokens.

Source: https://developers.cloudflare.com/workers-ai/platform/pricing/
Review on price changes. Unknown and paid-only models are never admitted.
The reservation is a conservative estimate, not a billing guarantee.
"""

RATES = {
    "@cf/meta/llama-3.2-1b-instruct": (2457, 18252),
    "@cf/meta/llama-3.2-3b-instruct": (4625, 30475),
    "@cf/meta/llama-3.1-8b-instruct-fp8-fast": (4119, 34868),
    "@cf/meta/llama-3.1-70b-instruct-fp8-fast": (26668, 204805),
    "@cf/meta/llama-3.1-8b-instruct": (25608, 75147),
    "@cf/meta/llama-3.1-8b-instruct-fp8": (13778, 26128),
    "@cf/meta/llama-3.1-8b-instruct-awq": (11161, 24215),
    "@cf/meta/llama-3-8b-instruct": (25608, 75147),
    "@cf/meta/llama-3-8b-instruct-awq": (11161, 24215),
    "@cf/meta/llama-2-7b-chat-fp16": (50505, 606061),
    "@cf/mistral/mistral-7b-instruct-v0.1": (10000, 17300),
    "@cf/google/gemma-3-12b-it": (31371, 50560),
    "@cf/qwen/qwq-32b": (60000, 90909),
    "@cf/qwen/qwen3-30b-a3b-fp8": (4625, 30475),
    "@cf/nvidia/nemotron-3-120b-a12b": (45455, 136364),
    "@cf/moonshotai/kimi-k2.5": (54545, 272727),
    "@cf/aisingapore/gemma-sea-lion-v4-27b-it": (31876, 50488),
    "@cf/google/gemma-4-26b-a4b-it": (9091, 27273),
    "@cf/ibm-granite/granite-4.0-h-micro": (1542, 10158),
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": (26668, 204805),
    "@cf/meta/llama-4-scout-17b-16e-instruct": (24545, 77273),
    "@cf/mistralai/mistral-small-3.1-24b-instruct": (31876, 50488),
    "@cf/openai/gpt-oss-120b": (31818, 68182),
    "@cf/openai/gpt-oss-20b": (18182, 27273),
    "@cf/qwen/qwen2.5-coder-32b-instruct": (60000, 90909),
    "@cf/qwen/qwen3.8-27b": (40909, 290909),
    "@cf/zai-org/glm-4.7-flash": (5500, 36400),
}


def required_units(model, max_input_bytes, max_output_tokens):
    """Reserve 25% headroom over the worker's conservative token estimate."""
    if model not in RATES:
        raise ValueError("unreviewed Cloudflare model")
    if (type(max_input_bytes) is not int or not 1 <= max_input_bytes <= 65536
            or type(max_output_tokens) is not int or not 1 <= max_output_tokens <= 8192):
        raise ValueError("invalid Cloudflare token limits")
    in_rate, out_rate = RATES[model]
    input_bound = 2 * max_input_bytes + 2048
    scaled = input_bound * in_rate + max_output_tokens * out_rate
    return max(1, (scaled * 5 + 3999999) // 4000000)
