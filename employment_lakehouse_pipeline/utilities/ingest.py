"""Reading files from the landing volume."""


def read_landing(spark, path: str):
    """Auto Loader over one folder of CSV files.

    Auto Loader remembers which files it has read, so each update of the pipeline
    picks up only files that are new since the last one.

    - Every column is read as text. Typing happens in silver, where a bad value
      can be counted instead of failing the load.
    - 'rescue' mode fixes the column list at the first file. If a later file adds
      or renames a column, its values go to _rescued_data and a rule flags it.
    """
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("cloudFiles.inferColumnTypes", "false")
        .option("cloudFiles.schemaEvolutionMode", "rescue")
        .option("header", "true")
        .load(path)
    )
