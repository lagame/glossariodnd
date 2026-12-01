# Glossário D&D

Vocabulário EN–PT-BR do projeto de revisão de D&D. Cada verbete tem um ID e dois estados separados, um de validação técnica e outro de aprovação editorial.

- [Glossário em Markdown](glossario-revisao.md) para consulta.
- [Termos em TSV](termos.tsv) para busca, automação e consulta por agentes de tradução.
- [Matriz de checagem psiônica](termos-criticos.tsv) para revisar ações, custos e condições.

Use os termos aprovados como referência editorial. Nos demais registros, trate o termo vigente e qualquer proposta como provisórios. Uma referência em revisão indica que o título ou a página impressa ainda exige confirmação. O TSV preserva as lacunas e os IDs de origem.

Na matriz, **não se aplica** identifica uma checagem de regra. Os termos associados a verbetes mantêm o estado editorial do glossário. Confira primeiro o original em inglês da versão correspondente e use traduções PT-BR como referência de vocabulário.

## Atualizar o recorte público

Com acesso à base editorial, coloque uma cópia do `controle.tsv` em `privado/` e execute no PowerShell:

```powershell
py -3 scripts/exportar_glossario.py
```

O gerador lê a cópia local, exporta os campos públicos e atualiza os dois arquivos derivados. Use `--input` para indicar outra cópia da base e `--output` para conferir a saída em outro diretório. Faça as correções na fonte editorial e regenere a saída. O diretório `privado/` fica ignorado pelo Git.
