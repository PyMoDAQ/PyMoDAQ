import socket

import numpy as np
import pytest

from pymodaq_utils.serialize import utils
from pymodaq_utils.serialize.mysocket import Socket, SocketString
from pymodaq_utils.serialize.serializer_legacy import Serializer, DeSerializer


class TestUtils:
    def test_int_roundtrip_big_endian(self):
        assert utils.int_to_bytes(258) == b'\x00\x00\x01\x02'
        assert utils.bytes_to_int(b'\x00\x00\x01\x02') == 258

    def test_int_to_bytes_errors(self):
        with pytest.raises(ValueError):
            utils.int_to_bytes(-1)
        with pytest.raises(TypeError):
            utils.int_to_bytes(1.5)

    def test_bytes_to_int_errors(self):
        with pytest.raises(TypeError):
            utils.bytes_to_int('abcd')
        with pytest.raises(AssertionError):
            utils.bytes_to_int(b'abc')

    def test_split_and_get_int(self):
        assert utils.split_nbytes(b'abcdef', 2) == (b'ab', b'cdef')
        assert utils.get_int_from_bytes(b'\x00\x00\x00\x05xyz') == (5, b'xyz')

    def test_str_len_to_bytes(self):
        assert utils.str_len_to_bytes('héllo') == ('héllo'.encode(), utils.int_to_bytes(6))
        assert utils.str_len_to_bytes(b'ab') == (b'ab', utils.int_to_bytes(2))
        assert utils.str_len_to_bytes(12) == (b'12', utils.int_to_bytes(2))

    def test_str_to_bytes_type_error(self):
        with pytest.raises(TypeError):
            utils.str_to_bytes(b'x')
        assert utils.bytes_to_string(utils.str_to_bytes('é')) == 'é'

    def test_bytes_to_scalar_and_array(self):
        arr = np.arange(6, dtype=np.float32).reshape(2, 3)
        assert utils.bytes_to_scalar(np.float64(2.5).tobytes(), np.float64) == 2.5
        out = utils.bytes_to_nd_array(arr.tobytes(), np.float32, (2, 3))
        np.testing.assert_array_equal(out, arr)
        assert utils.bytes_to_nd_array(np.float32(3).tobytes(), np.float32, ()).shape == (1,)


class TestSocketString:
    def test_reads_consume_bytes(self):
        s = SocketString(b'abcdef')
        assert s.check_received_length(2) == b'ab'
        assert s.get_first_nbytes(3) == b'cde'
        assert s.to_bytes() == b'f'


class TestSocketSending:
    def test_check_sended_rejects_non_bytes(self):
        with pytest.raises(TypeError):
            Socket(None).check_sended('abc')

    def test_check_sended_loops_on_partial_send(self):
        class Partial:
            def __init__(self):
                self.sent = b''

            def send(self, data):
                self.sent += data[:3]
                return min(3, len(data))

        fake = Partial()
        Socket(fake).check_sended(b'0123456789')
        assert fake.sent == b'0123456789'

    def test_serializer_over_localhost_socket(self):
        server = socket.socket()
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        client = socket.create_connection(server.getsockname(), timeout=5)
        conn, _ = server.accept()
        conn.settimeout(5)
        try:
            Socket(client).check_sended_with_serializer('hello')
            assert DeSerializer(Socket(conn)).string_deserialization() == 'hello'
        finally:
            client.close()
            conn.close()
            server.close()


class TestSerializerRoundtrip:
    def test_string(self):
        b = Serializer('héllo').to_bytes()
        assert DeSerializer(b).string_deserialization() == 'héllo'

    def test_scalar_and_bool(self):
        assert DeSerializer(Serializer().scalar_serialization(3.5)).scalar_deserialization() == 3.5
        assert DeSerializer(Serializer().scalar_serialization(1)).boolean_deserialization() is True
        assert DeSerializer(Serializer().scalar_serialization(0)).boolean_deserialization() is False

    @pytest.mark.xfail(strict=True, raises=ValueError,
                       reason='bytes_deserialization unpacks (bstr, _) but the factory returns bytes only')
    def test_bytes(self):
        b = Serializer().bytes_serialization(b'\x00\x01xyz')
        assert DeSerializer(b).bytes_deserialization() == b'\x00\x01xyz'

    def test_ndarray(self):
        arr = np.arange(12, dtype=np.int16).reshape(3, 4)
        out = DeSerializer(Serializer(arr).to_bytes()).ndarray_deserialization()
        np.testing.assert_array_equal(out, arr)
        assert out.dtype == arr.dtype

    def test_list(self):
        out = DeSerializer(Serializer().list_serialization(['a', 2, 'b'])).list_deserialization()
        assert out == ['a', 2, 'b']

    def test_type_and_object_uses_stored_obj_when_none(self):
        b = Serializer('stored').type_and_object_serialization()
        assert DeSerializer(b).type_and_object_deserialization() == 'stored'

    def test_b64_roundtrip(self):
        b64 = Serializer('b64').to_b64_string()
        assert isinstance(b64, str)
        assert DeSerializer.from_b64_string(b64).string_deserialization() == 'b64'

    def test_message_length_prefix(self):
        b = Serializer('abc').to_bytes()
        assert DeSerializer(b).get_message_length() == len(b) - 4

    def test_sequential_messages_share_stream(self):
        b = Serializer('one').to_bytes() + Serializer('two').to_bytes()
        d = DeSerializer(b)
        assert d.string_deserialization() == 'one'
        assert d.string_deserialization() == 'two'
