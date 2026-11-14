# Groupsum Package Index Contracts

The distribution includes `index-v1.schema.json`, a JSON Schema for the data decoded from a UTF-8 TOML index. The Python API provides `schema()`, `validate(mapping)`, `loads(text)`, and `load(path)`. Invalid input raises `IndexValidationError`.

Validation covers record structure, portable paths, layer and package references, dependency policy, and cycles. Any language can use the bundled schema and implement the semantic rules described in the [repository contract](https://github.com/groupsum/package-index/blob/master/README.md).
