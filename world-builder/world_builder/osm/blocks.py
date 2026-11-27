"""Lettura dei fileblock PBF, senza ricostruire geometrie OSM.

Numeri e tipi dei campi seguono lo schema pubblico OSM-binary:
https://github.com/openstreetmap/OSM-binary/tree/master/osmpbf
Le definizioni parziali ignorano tag/metadata non necessari all'indice.
"""

import struct
import zlib

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory


def _messages():
    """Definisce i campi protobuf necessari a leggere struttura, coordinate e riferimenti del PBF."""
    schema = descriptor_pb2.FileDescriptorProto(name="world_pbf_index.proto", package="worldpbf", syntax="proto2")
    F = descriptor_pb2.FieldDescriptorProto

    def message(name, fields):
        """Aggiunge allo schema parziale un messaggio e i tipi dei suoi campi."""
        msg = schema.message_type.add(name=name)
        for name, number, kind, repeated, subtype, default in fields:
            field = msg.field.add(name=name, number=number, type=kind,
                                 label=F.LABEL_REPEATED if repeated else F.LABEL_OPTIONAL)
            if subtype:
                field.type_name = ".worldpbf." + subtype
            if default is not None:
                field.default_value = str(default)
            if repeated and kind != F.TYPE_MESSAGE and kind != F.TYPE_BYTES:
                field.options.packed = True

    def f(name, number, kind, repeated=False, subtype=None, default=None):
        """Descrive un campo protobuf senza includere tag e metadati non richiesti dall'indice."""
        return name, number, kind, repeated, subtype, default

    message("BlobHeader", [f("type", 1, F.TYPE_STRING), f("datasize", 3, F.TYPE_INT32)])
    message("Blob", [f("raw", 1, F.TYPE_BYTES), f("raw_size", 2, F.TYPE_INT32),
                     f("zlib_data", 3, F.TYPE_BYTES)])
    message("HeaderBlock", [f("required_features", 4, F.TYPE_BYTES, True)])
    message("StringTable", [f("s", 1, F.TYPE_BYTES, True)])
    message("Node", [f("id", 1, F.TYPE_SINT64), f("lat", 8, F.TYPE_SINT64), f("lon", 9, F.TYPE_SINT64)])
    message("DenseNodes", [f("id", 1, F.TYPE_SINT64, True), f("lat", 8, F.TYPE_SINT64, True),
                           f("lon", 9, F.TYPE_SINT64, True)])
    message("Way", [f("id", 1, F.TYPE_INT64), f("refs", 8, F.TYPE_SINT64, True)])
    message("Relation", [f("id", 1, F.TYPE_INT64), f("keys", 2, F.TYPE_UINT32, True), f("vals", 3, F.TYPE_UINT32, True),
                         f("memids", 9, F.TYPE_SINT64, True), f("types", 10, F.TYPE_INT32, True)])
    message("PrimitiveGroup", [f("nodes", 1, F.TYPE_MESSAGE, True, "Node"),
                               f("dense", 2, F.TYPE_MESSAGE, False, "DenseNodes"),
                               f("ways", 3, F.TYPE_MESSAGE, True, "Way"),
                               f("relations", 4, F.TYPE_MESSAGE, True, "Relation")])
    message("PrimitiveBlock", [f("stringtable", 1, F.TYPE_MESSAGE, False, "StringTable"),
                               f("primitivegroup", 2, F.TYPE_MESSAGE, True, "PrimitiveGroup"),
                               f("granularity", 17, F.TYPE_INT32, default=100),
                               f("lat_offset", 19, F.TYPE_INT64, default=0),
                               f("lon_offset", 20, F.TYPE_INT64, default=0)])
    pool = descriptor_pool.DescriptorPool()
    pool.Add(schema)
    return {name: message_factory.GetMessageClass(pool.FindMessageTypeByName("worldpbf." + name))
            for name in ("BlobHeader", "Blob", "HeaderBlock", "PrimitiveBlock")}


MESSAGES = _messages()
LIMIT = 64 * 1024**2


def read_frame(source):
    """Restituisce (tipo, bytes originali, payload decompresso) dal cursore attuale."""
    prefix = source.read(4)
    if not prefix:
        return None
    if len(prefix) != 4:
        raise ValueError("PBF troncato: prefisso del blocco incompleto")
    header_size = struct.unpack(">I", prefix)[0]
    if not 0 < header_size <= 65536:
        raise ValueError("Header di blocco PBF non valido")
    header_bytes = source.read(header_size)
    if len(header_bytes) != header_size:
        raise ValueError("PBF troncato: header incompleto")
    header = MESSAGES["BlobHeader"].FromString(header_bytes)
    if not 0 < header.datasize <= LIMIT:
        raise ValueError("Dimensione blocco PBF non valida")
    blob_bytes = source.read(header.datasize)
    if len(blob_bytes) != header.datasize:
        raise ValueError("PBF troncato: blocco incompleto")
    blob = MESSAGES["Blob"].FromString(blob_bytes)
    if blob.HasField("raw"):
        payload = blob.raw
    elif blob.HasField("zlib_data"):
        decoder = zlib.decompressobj()
        payload = decoder.decompress(blob.zlib_data, LIMIT + 1)
        if not decoder.eof or decoder.unused_data or len(payload) > LIMIT:
            raise ValueError("Blocco PBF compresso non valido o troppo grande")
    else:
        raise ValueError("Compressione PBF non supportata dall'indice: servono raw o zlib")
    if len(payload) > LIMIT or (blob.HasField("raw_size") and blob.raw_size != len(payload)):
        raise ValueError("Dimensione decompressa PBF incoerente")
    return header.type, prefix + header_bytes + blob_bytes, payload
