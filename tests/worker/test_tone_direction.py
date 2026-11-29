from worker.voice_dna_charts import build_chart_data
from worker.voice_dna_models import VoiceDnaProfile
from worker.stylometry import compute_metrics


def test_tone_display_reverses_only_formality_and_respect():
    profile=VoiceDnaProfile(tone_dimensions={'funny_serious':20,'formal_casual':30,'respectful_irreverent':40,'enthusiastic_matter_of_fact':70})
    chart=build_chart_data(compute_metrics([]),[],profile)['chart_tone_bars']
    assert chart['data']['datasets'][0]['data']==[20,70,60,70]
    assert chart['data']['labels'][1:3]==['Casual←→Formal','Irreverent←→Respectful']
    assert profile.tone_dimensions['formal_casual']==30
    empty=build_chart_data(compute_metrics([]),[],VoiceDnaProfile())['chart_tone_bars']
    assert empty['data']['datasets'][0]['data']==[None]*4
