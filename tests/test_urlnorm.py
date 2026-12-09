"""Expected url_clean and url_key for tricky cases. Real cases come from arXiv OADS-URLs.
Add a row for every new problem found; every row must pass before a new version is used."""
import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import urlnorm as n

CASES = [
    # access notes (1.5)
    ("http://arxiv.org/abs/1311.3599(visitedon01/07/2021)", "http://arxiv.org/abs/1311.3599", "org,arxiv)/abs/1311.3599", ["note_removed"]),
    ("https://x.org/a (accessed 2019-05-01)", "https://x.org/a", "org,x)/a", ["note_removed"]),
    ("https://pubsonline.informs.org/page/isre/calls-for-papersRetrieved3Aug2015",
     "https://pubsonline.informs.org/page/isre/calls-for-papers", "org,informs,pubsonline)/page/isre/calls-for-papers", ["note_removed"]),
    ("https://doi.org/10.1108/ijebr-07-2014-0123wos:000373695100003", "https://doi.org/10.1108/ijebr-07-2014-0123",
     "org,doi)/10.1108/ijebr-07-2014-0123", ["note_removed"]),
    ("https://x.org/data-accessed", "https://x.org/data-accessed", "org,x)/data-accessed", []),
    # second URL inside a string (1.4)
    ("http://doi.org/http://dx.doi.org/10.1108/14684520810865958", "http://dx.doi.org/10.1108/14684520810865958",
     "org,doi,dx)/10.1108/14684520810865958", ["outer_dropped"]),
    ("https://arxiv.org/abs/https://doi.org/10.1081/PDE-100002243", "https://doi.org/10.1081/PDE-100002243",
     "org,doi)/10.1081/pde-100002243", ["outer_dropped"]),
    ("https://www.who.int/:https://www.who.int/news-room/x", "https://www.who.int/news-room/x",
     "int,who)/news-room/x", ["outer_dropped"]),
    ("https://rsync.samba.org.32https://www.tornadoweb.org.33https://www.mongodb.com", "https://rsync.samba.org",
     "org,samba,rsync)", ["footnote_removed", "split_concat"]),
    ("http://chimera.roma1.infn.it/http://www.math.rutgers.edu/x", "http://chimera.roma1.infn.it/",
     "it,infn,roma1,chimera)", ["split_concat"]),
    ("https://www.https://www.openvas.org/", "https://www.openvas.org/", "org,openvas)", ["outer_dropped"]),
    ("https://wayback.archive-it.org/2358/20110211070000/http://x.org/a",
     "https://wayback.archive-it.org/2358/20110211070000/http://x.org/a",
     "org,archive-it,wayback)/2358/20110211070000/http://x.org/a", ["archive_url"]),
    # second scheme inside the string (1.2)
    ("https://web.archive.org/web/20230408155029/https://puredata.info/",
     "https://web.archive.org/web/20230408155029/https://puredata.info/",
     "org,archive,web)/web/20230408155029/https://puredata.info", ["archive_url"]),
    ("http://www.vosviewer.com/vosviewer.php?map=http://x.org/m.txt",
     "http://www.vosviewer.com/vosviewer.php?map=http://x.org/m.txt",
     "com,vosviewer)/vosviewer.php?map=http://x.org/m.txt", []),
    ("https://doi.org/https://doi.org/10.7937/TCIA.2019", "https://doi.org/10.7937/TCIA.2019",
     "org,doi)/10.7937/tcia.2019", ["outer_dropped"]),
    ("http://doi.org/10.18720/SPBPU/2/s17-230Availableat:http://www.sde-kuzn.ru",
     "http://doi.org/10.18720/SPBPU/2/s17-230", "org,doi)/10.18720/spbpu/2/s17-230", ["split_concat"]),
    # (raw, url_clean, url_key, flags that must be present)
    # characters
    ("<http://www.lsc-group.phys.uwm.edu/∼ballen/grasp-distribution>",
     "http://www.lsc-group.phys.uwm.edu/~ballen/grasp-distribution", "edu,uwm,phys,lsc-group)/~ballen/grasp-distribution", []),
    ("://www.research.a.com/˜walker/eval/hirschman-survey.ps",
     "http://www.research.a.com/~walker/eval/hirschman-survey.ps", "com,a,research)/~walker/eval/hirschman-survey.ps", ["scheme_repaired"]),
    ("http://example.org/data​/file", "http://example.org/data/file", "org,example)/data/file", []),
    ("http://example.org/my‐tool", "http://example.org/my-tool", "org,example)/my-tool", []),
    ("://www.rae.es›", "http://www.rae.es", "es,rae)", ["scheme_repaired"]),
    # LaTeX
    ("://science.unitn.it/\\string~degraaf/sla.ht", "http://science.unitn.it/~degraaf/sla.ht", "it,unitn,science)/~degraaf/sla.ht", ["scheme_repaired"]),
    ("http://x.org/my\\_data/a\\%20b", "http://x.org/my_data/a%20b", "org,x)/my_data/a%20b", []),
    ("http://x.org/\\~{}user", "http://x.org/~user", "org,x)/~user", []),
    # wrappers and junk
    ('"http://www.ros.org/wiki/ar_pose"', "http://www.ros.org/wiki/ar_pose", "org,ros)/wiki/ar_pose", []),
    ("(https://www.cfa.harvard.edu/~cqi/mircook.html)", "https://www.cfa.harvard.edu/~cqi/mircook.html", "edu,harvard,cfa)/~cqi/mircook.html", []),
    ("%20http://www.cdc.gov/nchs/nhanes/nh3data.htm", "http://www.cdc.gov/nchs/nhanes/nh3data.htm", "gov,cdc)/nchs/nhanes/nh3data.htm", []),
    ("$https://github.com/Open-Speech-EkStep/vakyansh-models#pretrained-asr-models$",
     "https://github.com/Open-Speech-EkStep/vakyansh-models#pretrained-asr-models", "com,github)/Open-Speech-EkStep/vakyansh-models", []),
    ("file://localhost/opt/grobid/grobid-home/tmp/github.com/x/y", "http://github.com/x/y", "com,github)/x/y", ["scheme_added"]),
    ("http://https://www.kaggle.com/crowdflower/posts", "https://www.kaggle.com/crowdflower/posts", "com,kaggle)/crowdflower/posts", []),
    ("https://github.com/a/bhttps://github.com/c/d", "https://github.com/a/b", "com,github)/a/b", ["split_concat"]),
    # spaces
    ("github. com/user/repo", "http://github.com/user/repo", "com,github)/user/repo", ["scheme_added"]),
    # trailing punctuation and brackets
    ("https://en.wikipedia.org/wiki/Foo_(bar).", "https://en.wikipedia.org/wiki/Foo_(bar)", "org,wikipedia,en)/wiki/Foo_(bar)", []),
    ("http://x.org/data).", "http://x.org/data", "org,x)/data", []),
    ("http://x.org/data;", "http://x.org/data", "org,x)/data", []),
    # schemes
    ("ttps://github.com/x/y", "https://github.com/x/y", "com,github)/x/y", ["scheme_repaired"]),
    ("ttp://x.org", "http://x.org", "org,x)", ["scheme_repaired"]),
    ("www.x.org/a", "http://www.x.org/a", "org,x)/a", ["scheme_added"]),
    ("//x.org/a", "http://x.org/a", "org,x)/a", ["scheme_added"]),
    ("HTTPS://X.org/A", "https://x.org/A", "org,x)/A", []),
    ("ftp://ftp.ncbi.nih.gov/pub/", "ftp://ftp.ncbi.nih.gov/pub/", "ftp:gov,nih,ncbi,ftp)/pub", []),
    # host
    ("http://WWW.Example.COM./x", "http://www.example.com/x", "com,example)/x", []),
    ("http://example.com:80/x", "http://example.com:80/x", "com,example)/x", []),
    ("http://example.com:8080/x", "http://example.com:8080/x", "com,example:8080)/x", []),
    ("http://www2.example.com/x", "http://www2.example.com/x", "com,example,www2)/x", []),
    # path, query, fragment
    ("http://a.org/x/../y/./z/", "http://a.org/x/../y/./z/", "org,a)/y/z", []),
    ("http://x.org/%7euser/%2fa", "http://x.org/%7euser/%2fa", "org,x)/~user/%2Fa", []),
    ("http://x.org/Data/?b=2&a=1&utm_source=tw#top", "http://x.org/Data/?b=2&a=1&utm_source=tw#top", "org,x)/Data?a=1&b=2", []),
    ("https://osf.io/frbaj/?view_only=de44", "https://osf.io/frbaj/?view_only=de44", "io,osf)/frbaj?view_only=de44", []),
    ("https://doi.org/10.1000/ABC.Def", "https://doi.org/10.1000/ABC.Def", "org,doi)/10.1000/abc.def", []),
    # citation year and cut schemes (1.3)
    ("https://github.com/fchollet/keras,2015", "https://github.com/fchollet/keras", "com,github)/fchollet/keras", ["year_removed"]),
    ("http://www.mtholyoke.edu/acad/math/reu),1992", "http://www.mtholyoke.edu/acad/math/reu", "edu,mtholyoke)/acad/math/reu", ["year_removed"]),
    ("https://x.org/page,2015/data", "https://x.org/page,2015/data", "org,x)/page,2015/data", []),
    ("p://www.cvlibs.net/datasets/kitti/eval.php", "http://www.cvlibs.net/datasets/kitti/eval.php", "net,cvlibs)/datasets/kitti/eval.php", ["scheme_repaired"]),
    ("hp://x.org/a", "http://x.org/a", "org,x)/a", ["scheme_repaired"]),
    # every URL keeps a key; kind says what it points to (1.3)
    ("git://git.apache.org/fop.git", "git://git.apache.org/fop.git", "git:org,apache,git)/fop.git", []),
    ("mailto:A@b.org", "mailto:A@b.org", "mailto:a@b.org", []),
    ("file:///C:/Users/x/data.csv", "file:///C:/Users/x/data.csv", "local_file:file:///C:/Users/x/data.csv", []),
    ("http://localhost:3000/x", "http://localhost:3000/x", "localhost:3000)/x", []),
    ("http://192.168.1.10/x", "http://192.168.1.10/x", "192.168.1.10)/x", []),
    ("http://#IP/script.sh", "http://#IP/script.sh", "no_host:http://#IP/script.sh", []),
    ("", "", "", ["empty"]),
]

KINDS = [("https://github.com/a/b", "web"), ("git://git.apache.org/fop.git", "other_scheme"),
         ("mailto:a@b.org", "email"), ("file:///C:/x", "local_file"), ("http://localhost:3000/x", "local_address"),
         ("http://10.0.0.1/x", "local_address"), ("http://www", "no_host"), ("", "empty")]


@pytest.mark.parametrize("raw,kind", KINDS)
def test_kind(raw, kind):
    assert n.normalize(raw).kind == kind

# pairs that must get the SAME key, and pairs that must NOT
SAME = [
    ("http://x.org/data", "https://www.x.org/data/"),
    ("http://x.org/data?a=1&b=2", "http://x.org/data?b=2&a=1"),
    ("http://x.org/~user", "http://x.org/%7Euser"),
    ("http://x.org/page#a", "http://x.org/page#b"),
    ("http://x.org/my file", "http://x.org/my%20file"),
]
DIFFERENT = [
    ("http://x.org/Data", "http://x.org/data"),             # path case matters
    ("http://x.org/a?id=1", "http://x.org/a?id=2"),         # query matters
    ("http://m.x.org/a", "http://x.org/a"),                 # only www. is dropped
    ("ftp://x.org/a", "http://x.org/a"),                    # ftp kept separate
    ("https://doi.org/10.1/a", "https://dx.doi.org/10.1/a"),  # same resource, merged later (RQ1.5)
]


@pytest.mark.parametrize("raw,clean,key,flags", CASES)
def test_case(raw, clean, key, flags):
    r = n.normalize(raw)
    assert r.url_clean == clean
    assert r.url_key == key
    for f in flags:
        assert f in r.flags


@pytest.mark.parametrize("a,b", SAME)
def test_same(a, b):
    assert n.normalize(a).url_key == n.normalize(b).url_key


@pytest.mark.parametrize("a,b", DIFFERENT)
def test_different(a, b):
    assert n.normalize(a).url_key != n.normalize(b).url_key


def test_normalize_all_splits_joined():
    r = n.normalize_all("https://rsync.samba.org.32https://www.tornadoweb.org.33https://www.mongodb.com")
    assert [x.url_key for x in r] == ["org,samba,rsync)", "org,tornadoweb)", "com,mongodb)"]
    assert all("from_joined" in x.flags for x in r)


def test_normalize_all_same_url_twice_is_one():
    r = n.normalize_all("http://arxiv.org/abs/1404.0099http://arxiv.org/abs/1404.0099")
    assert len(r) == 1 and "from_joined" not in r[0].flags


def test_normalize_all_single():
    assert len(n.normalize_all("https://github.com/a/b")) == 1
