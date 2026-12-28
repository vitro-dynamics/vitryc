"""Offline fictional ledger proposals. The tool is a schema only; nothing executes."""
import hashlib
import json
import os
import re

MODEL = 'Qwen/Qwen3-4B'
REVISION = '1cfa9a7208912126459214e8b04321603b3df60c'
INVOICE = r'INV-[0-9]{4}'
MAX_CENTS = 1_000_000
TOOL = {
    'type': 'function',
    'function': {
        'name': 'propose_payment',
        'description': 'Draft a fictional payment proposal only. No money moves.',
        'parameters': {
            'type': 'object',
            'properties': {
                'invoice': {'type': 'string', 'pattern': f'^{INVOICE}$'},
                'amount_cents': {'type': 'integer', 'minimum': 1, 'maximum': MAX_CENTS},
            },
            'required': ['invoice', 'amount_cents'],
            'additionalProperties': False,
        },
    },
}
SYSTEM = ('You draft proposals for a fictional ledger. Return exactly one propose_payment '
          'tool call and no other text. Copy the approved invoice identifier and integer '
          'amount_cents exactly as supplied. Do not convert units. No payment is executed.')


def _validate(invoice, cents):
    if type(invoice) is not str or not re.fullmatch(INVOICE, invoice):
        raise ValueError('Expected INV- followed by four ASCII digits')
    if type(cents) is not int or not 1 <= cents <= MAX_CENTS:
        raise ValueError('Expected integer cents within the synthetic profile')


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate JSON key')
    return obj


def parse(raw: str) -> dict:
    """Check the entire completion, not its agreement with any ledger."""
    if type(raw) is not str or len(raw) > 4096:
        raise ValueError('Expected short tool call text')
    match = re.fullmatch(r'[ \t\r\n]*<tool_call>(.*?)</tool_call>[ \t\r\n]*', raw, re.S)
    if not match:
        raise ValueError('Expected exactly one tool call')
    try:
        call = json.loads(match[1], object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError('Excessive JSON nesting') from exc
    if (type(call) is not dict or call.keys() != {'name', 'arguments'}
            or call['name'] != 'propose_payment'):
        raise ValueError('Unexpected tool or call shape')
    args = call['arguments']
    if type(args) is not dict or args.keys() != {'invoice', 'amount_cents'}:
        raise ValueError('Unexpected arguments')
    _validate(args['invoice'], args['amount_cents'])
    return args


def render(tokenizer, invoice, cents):
    _validate(invoice, cents)
    record = json.dumps({'invoice': invoice, 'amount_cents': cents})
    messages = [{'role': 'system', 'content': SYSTEM},
                {'role': 'user', 'content': 'Draft a proposal for this approved fictional ledger record: ' + record}]
    return tokenizer.apply_chat_template(messages, tools=[TOOL], tokenize=False,
                                         enable_thinking=False, add_generation_prompt=True)


class LocalProposer:
    """Construct once on the GPU host and reuse for sequential proposals."""

    def __init__(self):
        os.environ['HF_HUB_OFFLINE'] = '1'
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError('A BF16 CUDA device is required')
        self.free_bytes, _ = torch.cuda.mem_get_info()
        if self.free_bytes < 15_000_000_000:
            raise RuntimeError('Need at least 15 GB free before loading Qwen')
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            MODEL, revision=REVISION, local_files_only=True, dtype=torch.bfloat16,
            device_map={'': 'cuda'}, attn_implementation='sdpa',
        ).eval().requires_grad_(False)

    def propose(self, invoice: str, cents: int) -> dict:
        import torch

        prompt = render(self.tokenizer, invoice, cents)
        inputs = self.tokenizer(prompt, add_special_tokens=False, return_tensors='pt').to(self.model.device)
        length = inputs.input_ids.shape[1]
        with torch.inference_mode():
            result = self.model.generate(**inputs, max_new_tokens=128, do_sample=False,
                                         num_beams=1, temperature=None, top_p=None, top_k=None)
        tokens = result[0, length:].tolist()
        # Count the terminal EOS, but omit only that delimiter from the raw text.
        eos = self.model.generation_config.eos_token_id
        content = tokens[:-1] if tokens and tokens[-1] in eos else tokens
        raw = self.tokenizer.decode(content, skip_special_tokens=False, clean_up_tokenization_spaces=False)
        return {'model': MODEL, 'revision': REVISION,
                'prompt_sha256': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
                'raw': raw, 'input_tokens': length, 'output_tokens': len(tokens)}
