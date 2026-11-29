from db.models import ChannelParseJob


def test_median_excludes_missing_and_is_not_average():
    job = ChannelParseJob(
        posts=[{"views": 0}, {"views": 10}, {"views": 20}, {"views": 10000}, {"views": None}]
    )
    assert job.median_views == 15
    job.posts = [{"views": 1}, {"views": 2}, {"views": 1000}]
    assert job.median_views == 2
    job.posts = [{"views": None}]
    assert job.median_views is None
