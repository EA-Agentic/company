import re,pathlib
css=pathlib.Path('apps/web/src/ui/tokens.css').read_text()
design=pathlib.Path('DESIGN.md').read_text().split('colors:\n')[1].split('typography:')[0]
count=0
for i,section in enumerate(design.split('  dark:')):
 for role,c in re.findall(r'    (\w+): "(#[\da-f]+)"',section):
  name=re.sub('[A-Z]',lambda m:'-'+m.group().lower(),role)
  value=re.search(r'--ux-'+name+r':light-dark\((#[a-f0-9]+),(#[a-f0-9]+)\)',css).group(i+1)
  assert value==c,(role,c,value)
  count+=1
print(count,'palette entries match')
