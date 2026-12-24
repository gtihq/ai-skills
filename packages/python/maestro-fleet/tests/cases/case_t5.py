import sys; sys.path.insert(0,sys.argv[1]); import council as c
assert not c.portuguese("A透析 define os módulos") and not c.portuguese("Não é да") and c.portuguese("Conclui a página: preço em R$ 5, “ótimo” → ok") and not c.portuguese("Adds the button")
v=c.Conductor.read("m",'{"verdict":"approve","summary":"a \u2014 é","notes":["x\u2014y"]}'); assert v["summary"]=="a, é" and v["notes"]==["x, y"]
print("tests7 ok")
