"""Recompute deterministic Voice metrics from saved posts; no AI calls or data deletion."""

import asyncio
from statistics import median
from sqlalchemy import select
from db.models import ChannelParseJob, ChannelVoiceReport
from db.session import get_sessionmaker, get_engine
from shared.documents import ChannelPost
from worker.stylometry import compute_metrics
from worker.voice_dna import render_report_markdown
from worker.voice_dna_charts import build_chart_data
from worker.voice_dna_models import PostVoiceAnalysis, VoiceDnaProfile, ReportSections
from worker.voice_evidence import ground_sections


async def main():
    count = 0
    async with get_sessionmaker()() as session:
        reports = (
            await session.scalars(
                select(ChannelVoiceReport)
                .where(ChannelVoiceReport.status == "done")
                .with_for_update()
            )
        ).all()
        for report in reports:
            job = await session.get(ChannelParseJob, report.job_id)
            posts = [ChannelPost.model_validate(p) for p in job.posts]
            posts.sort(key=lambda p: p.published_at.isoformat() if p.published_at else "")
            analyses = [
                PostVoiceAnalysis.model_validate(a) for a in report.post_analyses_json or []
            ]
            if [p.id for p in posts] != [a.post_id for a in analyses]:
                print("Skipped unaligned report", report.id)
                continue
            metrics = compute_metrics(posts)
            profile = VoiceDnaProfile.model_validate(report.profile_json)
            profile.radar.update(
                rhythm=metrics.radar["rhythm"], specificity=metrics.radar["specificity"]
            )
            sections = ReportSections.model_validate(report.report_sections_json)
            grounded = ground_sections(sections.model_copy(deep=True), metrics, analyses, profile)
            sections.structure.rhythm_analysis = grounded.structure.rhythm_analysis
            views = [p.views for p in posts if p.views is not None]
            keys = [
                text
                for text in sections.insights.key_insights
                if not text.startswith(
                    ("Средние просмотры:", "Медиана просмотров:", "Выборка:", "Эмодзи:")
                )
            ]
            keys[:0] = [
                f"Выборка: {len(posts)} публикаций. Средняя длина: {metrics.avg_words:.1f} слова.",
                f"Эмодзи: {metrics.emoji_per_100_words:.2f} на 100 слов.",
                (
                    f"Медиана просмотров: {median(views):g}; известны для {len(views)} из {len(posts)} постов."
                    if views
                    else "Просмотры недоступны."
                ),
            ]
            sections.insights.key_insights = keys
            report.metrics_json = metrics.model_dump()
            report.profile_json = profile.model_dump()
            report.chart_data_json = build_chart_data(metrics, analyses, profile)
            report.report_sections_json = sections.model_dump()
            report.report_md = render_report_markdown(sections, report.chart_data_json, profile)
            count += 1
        await session.commit()
    await get_engine().dispose()
    print("Recomputed reports:", count)


if __name__ == "__main__":
    asyncio.run(main())
