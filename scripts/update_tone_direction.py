"""Project stored tone scores onto consistent display axes, without AI calls."""
import asyncio
from copy import deepcopy
from sqlalchemy import select
from db.models import ChannelVoiceReport
from db.session import get_sessionmaker,get_engine

async def main():
    async with get_sessionmaker()() as session:
        reports=(await session.scalars(select(ChannelVoiceReport).where(ChannelVoiceReport.status=='done').with_for_update())).all()
        count=0
        for report in reports:
            charts=deepcopy(report.chart_data_json or {})
            chart=charts.get('chart_tone_bars')
            if not chart:continue
            tones=(report.profile_json or {}).get('tone_dimensions',{})
            chart['data']['labels']=['Funny←→Serious','Casual←→Formal','Irreverent←→Respectful','Enthusiastic←→Matter-of-fact']
            chart['data']['datasets'][0]['data']=[tones.get('funny_serious'),100-tones['formal_casual'] if 'formal_casual' in tones else None,100-tones['respectful_irreverent'] if 'respectful_irreverent' in tones else None,tones.get('enthusiastic_matter_of_fact')]
            report.chart_data_json=charts;count+=1
        await session.commit()
        print('Updated tone charts:',count)
    await get_engine().dispose()

if __name__=='__main__':asyncio.run(main())
