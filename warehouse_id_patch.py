"""Apply only owner-approved warehouse ID binding to the pinned stock source."""
from pathlib import Path
import shutil,sys
def patch_source(root):
 path=Path(root)/'tg_agent_new.py'
 source=path.read_text(encoding='utf-8')
 old='matches = [s for s in stores if norm(s.get("name")) == norm(MS_STORE_NAME)]'
 new='matches = [select_store(stores)]'
 if old not in source and new not in source:raise ValueError('Stock source selection changed; review required')
 if old in source:
  source=source.replace(old,new,1)
  start=source.index('    expected_id =',source.index('def is_exact_ms_store_entry'))
  end=source.index('\n\ndef load_ms_stocks_dict',start)
  source=source[:start]+'    return exact_store_entry(entry, store)\n'+source[end:]
  source=source.replace('MS_STORE_NAME = os.getenv("MOYSKLAD_STORE_NAME", "МСК")','from moysklad_warehouses import select_store, exact_store_entry\nMS_STORE_NAME = "МСК"  # display label only')
  compile(source,str(path),'exec')
  path.write_text(source,encoding='utf-8')
 shutil.copyfile(Path(__file__).parent/'scripts'/'moysklad_warehouses.py',Path(root)/'moysklad_warehouses.py')

def patch_owner_holds(root):
 """Owner25Dec: preserve all quantities for exact numbered Noel clones."""
 root=Path(root)
 path=root/'stock_execution_fence.py'
 source=path.read_text(encoding='utf-8')
 anchor="EXPLICIT_HOLDS=frozenset(('122-zont-blue','titang-170ser','titang-170zel'))"
 replacement=anchor+" | frozenset(f'0-noelbag-green{i}' for i in range(1,41))"
 if replacement not in source:
  if source.count(anchor)!=1:raise ValueError('Owner holds source changed; review required')
  source=source.replace(anchor,replacement,1)
 compile(source,str(path),'exec')
 path.write_text(source,encoding='utf-8')
 # Check again at the last WB group intent boundary, including old saved plans.
 path=root/'stock_group_execution.py'
 source=path.read_text(encoding='utf-8')
 anchor="            snap,plan,approved,origin,_=store.run(r)\n"
 replacement=anchor+"            from stock_execution_fence import require_article_allowed\n            require_article_allowed(snap['article'])\n"
 if replacement not in source:
  if source.count(anchor)!=1:raise ValueError('Group intent source changed; review required')
  source=source.replace(anchor,replacement,1)
 compile(source,str(path),'exec')
 path.write_text(source,encoding='utf-8')


def patch_owner_gray_resume(root):
 """Owner29Dec explicit gray quantity supersedes the previous gray hard zero."""
 path=Path(root)/'stock_cabinet_policy.py'
 source=path.read_text(encoding='utf-8')
 for old,new in [("'68-4belts115-black','6-furcoat-gray'","'68-4belts115-black'"),("2435301373,3959073491","2435301373")]:
  if old not in source and new not in source:raise ValueError('Gray policy source changed')
  source=source.replace(old,new)
 compile(source,str(path),'exec')
 path.write_text(source,encoding='utf-8')

if __name__=='__main__':
 patch_source(sys.argv[1])
 patch_owner_holds(sys.argv[1])
 patch_owner_gray_resume(sys.argv[1])
