"""The data dictionary cannot drift from the tables."""
from utilities import dictionary

DOCUMENTED = [name for name in dictionary.COLUMNS]


def test_every_silver_and_gold_table_is_documented(pipeline):
    built = sorted(n for n in pipeline if not n.startswith("bronze."))
    assert built == sorted(DOCUMENTED)


def test_each_table_declares_the_dictionary_as_its_schema(pipeline):
    for name in DOCUMENTED:
        assert pipeline[name]["schema"] == dictionary.ddl(name), name
        assert pipeline[name]["comment"] == dictionary.TABLES[name], name


def test_columns_and_types_match_what_the_pipeline_builds(spark, pipeline):
    for name in DOCUMENTED:
        actual = [(f.name, f.dataType.simpleString()) for f in spark.read.table(name).schema.fields]
        documented = [(column, dtype) for column, dtype, _text in dictionary.COLUMNS[name]]
        assert actual == documented, name


def test_descriptions_are_usable_as_column_comments():
    for name, columns in dictionary.COLUMNS.items():
        names = [column for column, _dtype, _text in columns]
        assert len(names) == len(set(names)), name
        for column, _dtype, text in columns:
            assert 12 <= len(text) <= 220, (name, column)
            assert "'" not in text and "\n" not in text, (name, column)
            assert text.endswith("."), (name, column)
    for name, text in dictionary.TABLES.items():
        assert "'" not in text and len(text) > 40, name


def test_dictionary_table_lists_every_column(spark, pipeline):
    df = spark.read.table("gold.data_dictionary")
    assert df.count() == sum(len(c) for c in dictionary.COLUMNS.values())
    assert df.where("layer = 'gold' AND table_name = 'data_dictionary'").count() == len(dictionary.COLUMNS["gold.data_dictionary"])
    row = df.where("table_name = 'es_outcome_count' AND column_name = 'client_count'").first()
    assert row.data_type == "int" and "suppressed" in row.description
