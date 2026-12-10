from pathlib import Path
import sqlite3
import pandas as pd
import numpy as np
from scipy.stats import spearmanr
import argparse
from contextlib import closing



def analyze(csv_path, output, db):
    raw = pd.read_csv(csv_path)
    d = raw.rename(columns={'artist(s)_name':'artists','track_name':'track'}).copy()
    d.columns = d.columns.str.replace(r'^in_', '', regex=True).str.removesuffix('_%')
    platform = [c for c in d if c.endswith(('charts','playlists'))]
    for col in ['streams', *platform]:
        d[col] = pd.to_numeric(d[col].astype('string').str.replace(',', ''), errors='coerce').astype('float64')
    d['release_date'] = pd.to_datetime(d[['released_year','released_month','released_day']].set_axis(['year','month','day'],axis=1),errors='coerce').dt.strftime('%Y-%m-%d')
    for c in ['track','artists']:
        d[c] = d[c].str.strip()
    d['track_id'] = d.index + 1
    audio = ['bpm','danceability','valence','energy','acousticness','instrumentalness','liveness','speechiness']
    d.to_sql('source_tracks',db,index=False,if_exists='replace')
    db.executescript((Path(__file__).parent / "queries.sql").read_text().split("-- section --")[0])
    def sql(s): return pd.read_sql_query(s, db)
    t = sql('SELECT * FROM tracks ORDER BY streams DESC NULLS LAST, track_id')
    t['stream_rank'] = t.streams.rank(method='min',ascending=False)
    known = t.dropna(subset=['streams']).copy()
    credits = t[['track_id','artists','artist_count']].assign(artist=lambda x: x.artists.str.rstrip(', ').str.split(', ')).explode('artist')
    print('CREDIT MISMATCH',sum(credits.groupby('track_id').size()!= t.set_index('track_id').artist_count.sort_index()))
    credits['credit_count'] = credits.groupby('track_id').artist.transform('size')
    credits[['track_id','artist','credit_count']].to_sql('credits',db,index=False,if_exists='replace')
    print('QUALITY',len(t),len(known),t.release_date.min(),t.release_date.max(),t.release_date.isna().sum(),t.key.isna().sum(),t.cover_url.eq('Not Found').sum(),credits.artist.nunique())
    print('SUMMARY',known.streams.describe().to_dict(),known.head(10).streams.sum()/known.streams.sum())
    print('TOP SONGS\n',t[['track','artists','release_date','streams',*platform,'bpm','key','mode',*audio[1:]]].head(10).to_string(index=False))
    print('ARTISTS\n',sql("""
    WITH ranked AS (SELECT *, rank() OVER(ORDER BY streams DESC) stream_rank FROM tracks WHERE streams IS NOT NULL)
    SELECT artist, count(*) tracks, round(sum(streams/credit_count)/1e9,3) fraction_bn,
    round(sum(streams)/1e9,3) full_bn, sum(stream_rank<=20) top20, sum(stream_rank<=100) top100,
    min(stream_rank) best FROM ranked JOIN credits USING(track_id) GROUP BY artist ORDER BY fraction_bn DESC LIMIT 20
    """).to_string(index=False))
    print('TOP20 CREDITS',known.head(20).artists.tolist())
    print('PAIRS')
    def adjusted(frame,x,y):
        g=frame[[x,y,'released_year']].dropna()
        # Within-year ranks centered within each cohort, pooled across tracks.
        centered = g.groupby('released_year')[[x,y]].rank(pct=True)
        centered -= centered.groupby(g.released_year).transform('mean')
        return centered[x].corr(centered[y])
    num=['streams','released_year','released_month','released_day','artist_count',*platform,*audio]
    for c in num[1:]:
        g=t[['streams',c]].dropna()
        print(c,len(g),round(spearmanr(g.streams,g[c]).statistic,3),
              'within',round(adjusted(t,c,'streams'),3) if c!='released_year' else None)
    print('PLATFORM')
    platform_rows = []
    for c in platform:
        g=known.dropna(subset=[c])
        low,high=g[c].quantile([.25,.75])
        top=g[g[c]>=high]
        bottom=g[g[c]<=low]
        raw_pair=d[['streams',c]].dropna()
        platform_rows.append(dict(metric=c, n=len(g), missing=int(t[c].isna().sum()),
            zeros=int((g[c]==0).sum()), overall_rho=spearmanr(g.streams,g[c]).statistic,
            within_year_rho=adjusted(t,c,'streams'), raw_rho=spearmanr(raw_pair.streams,raw_pair[c]).statistic,
            low_cutoff=low, high_cutoff=high, low_n=len(bottom), high_n=len(top),
            low_median=bottom.streams.median(), high_median=top.streams.median()))
        print(c,'missing',t[c].isna().sum(),'zeros',sum(g[c]==0),'quartiles',low,high,'top/bottom N',len(top),len(bottom),'medians M',round(top.streams.median()/1e6),round(bottom.streams.median()/1e6),'raw rho',round(spearmanr(raw_pair.streams,raw_pair[c]).statistic,3),'leader',t.nlargest(1,c)[['track',c,'stream_rank']].values.tolist())
    g=known.dropna(subset=platform)
    pct=g[platform].rank(pct=True)
    g=g.assign(strongest=pct.idxmax(axis=1), tied=pct.eq(pct.max(axis=1),axis=0).sum(axis=1)>1)
    print('STRONGEST',sum(g.tied),g[~g.tied].groupby('strongest').streams.agg(['size','median']).to_string())
    strongest = g.loc[~g.tied].groupby('strongest').streams.agg(n='size', median='median').reset_index()
    p=known[num].corr(method='spearman')
    pairs=[(a,b,p.loc[a,b]) for i,a in enumerate(num) for b in num[i+1:] if a!='streams']
    print('INTER METRIC',sorted(pairs,key=lambda v:abs(v[2]),reverse=True)[:22])
    for c in ['released_year','released_month','released_day','artist_count','mode','key']:
        print(c,known.groupby(c,dropna=False).streams.agg(['size','median','sum']).sort_index().to_string())
    print('AUDIO MEDIANS',known[audio].median().to_dict(),known.head(20)[audio].median().to_dict())
    print('CORR 2022/23')
    for yr in [2022,2023]:
        g=known[known.released_year.eq(yr)]
        print(yr, len(g),g[['streams',*platform]].corr(method='spearman').streams.round(3).to_dict())
    assert sql('PRAGMA integrity_check').iloc[0,0]=='ok'
    assert t.streams.sum()==sql('SELECT sum(streams) AS n FROM tracks').iloc[0,0]
    ranked_metrics = ['streams', 'release_date', 'artist_count', *platform, *audio]
    long = t.melt(id_vars=['track_id','track','artists'],value_vars=ranked_metrics,var_name='metric').dropna()
    long.to_sql('metric_values',db,index=False,if_exists='replace')
    db.executescript((Path(__file__).parent / "queries.sql").read_text().split("-- section --")[1])
    ranks = sql('SELECT * FROM metric_leaderboard ORDER BY metric, metric_rank, track_id')
    print('METRIC LEADERS',ranks[ranks.metric_rank.eq(1)].groupby('metric').agg(n=('track','size'),example=('track','first'),value=('value','first')).to_string())
    for c in audio:
        cut=pd.qcut(known[c],4,duplicates='drop')
        print('BINS',c,known.groupby(cut,observed=True).streams.agg(['size','median']).to_dict('index'))
    print('COHORTS',known.assign(cohort=pd.cut(known.released_year,[1929,2009,2015,2020,2021,2022,2023])).groupby('cohort',observed=True).streams.agg(['size','median','sum']).to_string())
    print('Mismatch rows',credits.groupby('track_id').agg(expected=('artist_count','first'),parsed=('artist','size')).query('expected!=parsed').join(t.set_index('track_id')[['track','artists']]).to_string())
    # Whole-row duplicate sensitivity for the identity policy, including alternative rows with the same count.
    other=t.merge(d.groupby(['track','artists']).size().rename('reps'),on=['track','artists'])
    print(other.query('reps>1')[['track','artists','streams']].to_string(index=False))
    print('counts',len(ranks), known.head(20).released_year.value_counts().sort_index().to_dict())
    # Pairwise partial rank associations controlling for year and all other platform counts.
    complete=known[['streams','released_year',*platform]].dropna().rank()
    partial = {}
    for name in platform:
        design=complete.drop(columns=[name,'streams']).to_numpy()
        design=np.column_stack([np.ones(len(design)),design])
        outcomes=complete[[name,'streams']].to_numpy()
        resid=outcomes - design @ np.linalg.lstsq(design,outcomes,rcond=None)[0]
        partial[name] = np.corrcoef(resid.T)[0,1]
        print('PARTIAL', name, round(partial[name], 3))
    groups = []
    for c in ['released_year','released_month','released_day','artist_count','mode','key']:
        g = known.groupby(c,dropna=False).streams.agg(n='size',median='median',total='sum').reset_index()
        groups.append(g.rename(columns={c:'bucket'}).assign(dimension=c))
    for c in [*platform,*audio]:
        if c=='instrumentalness':
            buckets=pd.cut(known[c], [-1,0,100], labels=['zero','positive'])
        else:
            buckets=pd.qcut(known[c],4,duplicates='drop')
        grouped = known.groupby(buckets, observed=True).streams.agg(n='size',median='median',total='sum').reset_index(drop=True)
        groups.append(grouped.assign(dimension=c,bucket=[str(x) for x in buckets.cat.categories if (buckets==x).any()]))
    group_values=pd.concat(groups,ignore_index=True)
    group_values['bucket']=group_values.bucket.fillna('(missing)').astype(str)
    group_values.to_sql('group_values',db,index=False,if_exists='replace')
    db.executescript((Path(__file__).parent / "queries.sql").read_text().split("-- section --")[2])
    print('SHARE',known.streams.sum(), (known.streams>=1e9).sum(),known[known.released_year>=2021].shape[0])
    db.executescript((Path(__file__).parent / "queries.sql").read_text().split("-- section --")[3])
    stats = pd.DataFrame(platform_rows)
    stats['partial_rho'] = stats.metric.map(partial)
    artists = sql('SELECT * FROM artist_leaderboard ORDER BY split_streams DESC, artist')
    tables = {
        'song_rankings': ranks,
        'group_rankings': sql('SELECT * FROM group_leaderboard ORDER BY dimension, median_rank, bucket'),
        'artist_rankings': artists,
        'platform_associations': stats,
        'strongest_platform': strongest,
        'metric_correlations': p.rename_axis('metric').reset_index(),
        'song_profiles': sql('SELECT * FROM stream_leaderboard ORDER BY stream_rank, track_id LIMIT 20'),
    }
    for name, frame in tables.items():
        frame.to_csv(output / f'{name}.csv', index=False)
        if name in ('platform_associations', 'strongest_platform', 'metric_correlations'):
            frame.to_sql(name, db, index=False, if_exists='replace')

    from handout import write_handout
    write_handout(output, raw, t, known, platform, audio, tables)
    assert sql('PRAGMA integrity_check').iloc[0, 0] == 'ok'


def main():
    parser = argparse.ArgumentParser(description='Build the SQLite database, rankings and handout.')
    parser.add_argument('csv', nargs='?', type=Path,
                        default=Path(__file__).parent / 'Spotify Most Streamed Songs.csv')
    parser.add_argument('--output', type=Path, default=Path('results'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.output / 'spotify.sqlite')) as db:
        analyze(args.csv, args.output, db)


if __name__ == '__main__':
    main()
