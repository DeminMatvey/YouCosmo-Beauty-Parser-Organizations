import json
from types import SimpleNamespace
from unittest.mock import Mock

from parser_2gis.parser.parsers.main import MainParser


def make_parser(links, wait_side_effect=None):
    parser = MainParser.__new__(MainParser)
    parser._url = 'https://2gis.ru/krasnodar/search/test'
    parser._item_response_pattern = 'items/byid'
    parser._options = SimpleNamespace(
        skip_404_response=True,
        delay_between_clicks=0,
        max_records=100,
        use_gc=False,
    )
    parser._chrome_remote = Mock()
    parser._chrome_remote.get_responses.return_value = [{'mimeType': 'text/html', 'status': 200}]
    parser._get_links = Mock(return_value=links)
    parser._go_page = Mock(return_value=None)
    parser._wait_requests_finished = Mock(side_effect=wait_side_effect)
    return parser


def test_page_request_timeout_does_not_stop_parsing():
    parser = make_parser([], wait_side_effect=TimeoutError())
    writer = Mock()

    parser.parse(writer)

    parser._get_links.assert_called_once()
    parser._go_page.assert_called_once_with(2)
    writer.write.assert_not_called()


def test_item_timeout_skips_only_current_item():
    links = [
        SimpleNamespace(attributes={'href': 'firm/timeout'}),
        SimpleNamespace(attributes={'href': 'firm/success'}),
    ]
    parser = make_parser(links)
    parser._chrome_remote.perform_click.side_effect = [TimeoutError(), None]
    parser._chrome_remote.wait_response.return_value = {'status': 200}
    parser._chrome_remote.get_response_body.return_value = json.dumps({
        'result': {'items': [{'name': 'Успешная организация', 'preview': 'photo.jpg'}]},
    })
    writer = Mock()

    parser.parse(writer)

    assert parser._chrome_remote.perform_click.call_count == 2
    writer.write.assert_called_once()
    saved_doc = writer.write.call_args.args[0]
    assert saved_doc['result']['items'][0]['name'] == 'Успешная организация'
