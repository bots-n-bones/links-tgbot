async def test_search_all_branches_and_edit_keeps_post_button(client, other):
    from sqlalchemy import select
    from db.models import ChannelParseJob, User
    from db.session import get_sessionmaker
    response = await client.post('/api/posts', json={'text':'specialneedle https://example.com/article'})
    p=response.json()
    async with get_sessionmaker()() as s:
        u=await s.scalar(select(User).where(User.telegram_id==1001))
        s.add(ChannelParseJob(owner_user_id=u.id, requested_by_user_id=u.id, channel_username='sample',status='done',posts=[{'message_id':1,'post_url':'https://t.me/sample/1','text':'specialneedle channel body'}]))
        await s.commit()
    page=await client.get('/search?q=specialneedle')
    assert page.status_code==200 and 'channel body' in page.text and 'example.com' in page.text
    assert 'channel body' not in (await other.get('/search?q=specialneedle')).text
    key=p['links'][0]['key']
    edited=await client.patch(f'/api/links/{p["id"]}/{key}/priority',data={'priority':'high'})
    assert f'href="/posts/{p["id"]}"' in edited.text


async def test_inline_edit_retains_filter_context_in_tag_links(client):
    from urllib.parse import parse_qs, urlsplit
    from html.parser import HTMLParser
    post=(await client.post('/api/posts',json={'text':'https://example.com/context'})).json()
    key=post['links'][0]['key']
    await client.patch(f'/api/links/{post["id"]}/{key}',json={'tags':['testing','data'],'area':'other'})
    response=await client.patch(f'/api/links/{post["id"]}/{key}/priority',data={'priority':'high'},headers={'HX-Current-URL':'http://test/links?tag=testing,data&area=other&sort=date&q=example'})
    class Links(HTMLParser):
        values=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if tag=='a' and attrs.get('class')=='tag':self.values.append(attrs['href'])
    parser=Links();parser.feed(response.text)
    assert len(parser.values)==2
    for url in parser.values:
        params=parse_qs(urlsplit(url).query)
        assert params['q']==['example'] and params['area']==['other'] and params['sort']==['date']
        assert params['tag'] in [['testing'],['data']]
