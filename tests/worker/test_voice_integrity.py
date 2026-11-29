from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from worker.voice_dna import classify_posts_batch, compute_deterministic_profile_fields
from worker.voice_dna_models import PostVoiceAnalysis


def test_consistency_uses_observed_mode_shares():
    rows = [PostVoiceAnalysis(post_id=i) for i in range(4)]
    rows[0].register = 'formal'
    rows[0].body_structure = 'list'
    result = compute_deterministic_profile_fields(rows)
    assert result['style_consistency'] == pytest.approx((3 / 4 + 1) / 2)
    assert result['structure_consistency'] == pytest.approx((3 / 4 + 1 + 1) / 3)
    assert result['template_frequency'] == 3 / 4
    assert compute_deterministic_profile_fields([])['style_consistency'] == 0


@pytest.mark.asyncio
async def test_missing_classification_cannot_be_replaced_with_defaults(monkeypatch):
    client = SimpleNamespace(classify_posts_batch=AsyncMock(return_value=SimpleNamespace(items=[])))
    monkeypatch.setattr('worker.voice_dna.get_llm_client', lambda: client)
    with pytest.raises(ValueError, match='Incomplete'):
        await classify_posts_batch([SimpleNamespace(id=7, text='Actual post')], model='test')
