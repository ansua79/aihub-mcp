#!/usr/bin/env python3
"""
AI Hub MCP Server
AI Hub 데이터셋 검색 및 조회를 위한 MCP 서버
"""

import os
import asyncio
import json
from pathlib import Path
from typing import Any, Optional
from dotenv import load_dotenv
import httpx
from mcp.server import Server
from mcp.types import (
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
)

# .env 파일 로드
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)

# API 설정
BASE_URL = "https://api.aihub.or.kr"
AIHUB_APIKEY = os.getenv("AIHUB_APIKEY")

if not AIHUB_APIKEY:
    raise ValueError(
        "AIHUB_APIKEY not found. Please set it in .env file or environment variable."
    )

# MCP 서버 초기화
app = Server("aihub-mcp")


async def make_api_request(endpoint: str) -> str:
    """AI Hub API 요청 헬퍼 함수"""
    url = f"{BASE_URL}{endpoint}"
    headers = {
        "apikey": AIHUB_APIKEY,
        "User-Agent": "aihub-mcp/0.1.0"
    }

    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        try:
            response = await client.get(url, headers=headers)
            # AI Hub API가 502 상태코드를 반환하지만 데이터는 정상적으로 응답함
            # 따라서 502는 에러로 처리하지 않음
            if response.status_code not in [200, 502]:
                response.raise_for_status()

            # 인코딩 자동 감지 또는 여러 인코딩 시도
            # AI Hub API는 Content-Type 헤더에 charset 정보가 없어서 자동 감지가 필요
            try:
                # UTF-8 시도
                text = response.content.decode('utf-8')
            except UnicodeDecodeError:
                try:
                    # EUC-KR 시도
                    text = response.content.decode('euc-kr')
                except UnicodeDecodeError:
                    # CP949 시도 (Windows 한글 인코딩)
                    try:
                        text = response.content.decode('cp949')
                    except UnicodeDecodeError:
                        # 모두 실패하면 대체 문자로 디코딩
                        text = response.content.decode('utf-8', errors='replace')

            return text
        except httpx.HTTPError as e:
            return f"API 요청 실패: {str(e)}"
        except Exception as e:
            return f"API 요청 중 오류 발생: {str(e)}"


def parse_dataset_list(text: str) -> str:
    """데이터셋 목록 파싱 및 포맷팅"""
    try:
        # JSON 파싱 시도
        data = json.loads(text)
        if isinstance(data, list):
            result = "# AI Hub 데이터셋 목록\n\n"
            for item in data:
                if isinstance(item, dict):
                    dataset_key = item.get('dataSetSn', 'N/A')
                    title = item.get('dataSetNm', 'N/A')
                    field = item.get('fldNm', '')
                    result += f"**[{dataset_key}]** {title}"
                    if field:
                        result += f" (분야: {field})"
                    result += "\n"
            return result
        return text
    except json.JSONDecodeError:
        # JSON이 아니면 그대로 반환
        return text


def search_in_text(text: str, keyword: str) -> str:
    """텍스트에서 키워드 검색"""
    lines = text.split('\n')
    matched_lines = [line for line in lines if keyword.lower() in line.lower()]
    
    if matched_lines:
        return f"# 검색 결과: '{keyword}'\n\n" + '\n'.join(matched_lines)
    else:
        return f"'{keyword}'에 대한 검색 결과가 없습니다."


@app.list_tools()
async def list_tools() -> list[Tool]:
    """사용 가능한 도구 목록 반환"""
    return [
        Tool(
            name="list_datasets",
            description="AI Hub의 전체 데이터셋 목록을 조회합니다. 데이터셋 번호와 제목을 확인할 수 있습니다.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": []
            }
        ),
        Tool(
            name="get_dataset_details",
            description="특정 데이터셋의 상세 정보와 파일 구조를 조회합니다. 데이터셋 키(번호)가 필요합니다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "dataset_key": {
                        "type": "string",
                        "description": "조회할 데이터셋의 키(번호). 예: '593'"
                    }
                },
                "required": ["dataset_key"]
            }
        ),
        Tool(
            name="search_datasets",
            description="키워드로 데이터셋을 검색합니다. 제목, 분야, 설명에서 키워드를 찾습니다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "검색할 키워드. 예: '헬스케어', '음성', '이미지'"
                    }
                },
                "required": ["keyword"]
            }
        ),
        Tool(
            name="list_data_packages",
            description="AI Hub의 데이터패키지 목록을 조회합니다.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": []
            }
        ),
        Tool(
            name="get_package_details",
            description="특정 데이터패키지의 상세 정보를 조회합니다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "package_key": {
                        "type": "string",
                        "description": "조회할 데이터패키지의 키(번호). 예: '1'"
                    }
                },
                "required": ["package_key"]
            }
        ),
        Tool(
            name="get_download_info",
            description="데이터셋 다운로드 방법과 명령어를 제공합니다. aihubshell 스크립트를 사용한 다운로드 방법을 안내합니다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "dataset_key": {
                        "type": "string",
                        "description": "다운로드할 데이터셋의 키(번호). 예: '593'"
                    },
                    "file_keys": {
                        "type": "string",
                        "description": "다운로드할 파일 키. 'all'이면 전체 다운로드, 특정 번호를 입력하면 해당 파일만 다운로드. 기본값: 'all'",
                        "default": "all"
                    }
                },
                "required": ["dataset_key"]
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: Any) -> list[TextContent]:
    """도구 호출 핸들러"""
    
    if name == "list_datasets":
        # 데이터셋 목록 조회
        result = await make_api_request("/info/dataset.do")
        formatted_result = parse_dataset_list(result)
        return [TextContent(type="text", text=formatted_result)]
    
    elif name == "get_dataset_details":
        # 데이터셋 상세 정보 조회
        dataset_key = arguments.get("dataset_key")
        if not dataset_key:
            return [TextContent(type="text", text="dataset_key 파라미터가 필요합니다.")]
        
        result = await make_api_request(f"/info/{dataset_key}.do")
        return [TextContent(
            type="text",
            text=f"# 데이터셋 {dataset_key} 상세 정보\n\n{result}"
        )]
    
    elif name == "search_datasets":
        # 키워드 검색
        keyword = arguments.get("keyword")
        if not keyword:
            return [TextContent(type="text", text="keyword 파라미터가 필요합니다.")]
        
        # 데이터셋 목록을 가져와서 검색
        dataset_list = await make_api_request("/info/dataset.do")
        search_result = search_in_text(dataset_list, keyword)
        return [TextContent(type="text", text=search_result)]
    
    elif name == "list_data_packages":
        # 데이터패키지 목록 조회
        result = await make_api_request("/info/datapckage.do")
        return [TextContent(
            type="text",
            text=f"# AI Hub 데이터패키지 목록\n\n{result}"
        )]
    
    elif name == "get_package_details":
        # 데이터패키지 상세 정보 조회
        package_key = arguments.get("package_key")
        if not package_key:
            return [TextContent(type="text", text="package_key 파라미터가 필요합니다.")]

        result = await make_api_request(f"/info/pckage/{package_key}.do")
        return [TextContent(
            type="text",
            text=f"# 데이터패키지 {package_key} 상세 정보\n\n{result}"
        )]

    elif name == "get_download_info":
        # 데이터셋 다운로드 정보 제공
        dataset_key = arguments.get("dataset_key")
        file_keys = arguments.get("file_keys", "all")

        if not dataset_key:
            return [TextContent(type="text", text="dataset_key 파라미터가 필요합니다.")]

        # 다운로드 URL 생성
        download_url = f"https://api.aihub.or.kr/down/0.6/{dataset_key}.do?fileSn={file_keys}"

        # AI Hub 웹사이트 링크
        aihub_web_url = f"https://aihub.or.kr/aihubdata/data/view.do?dataSetSn={dataset_key}"

        # 다운로드 정보 생성
        download_info = f"""# 데이터셋 {dataset_key} 다운로드 방법

## AI Hub 웹페이지

데이터셋 상세 정보 및 추가 자료는 다음 링크에서 확인하세요:
🔗 **{aihub_web_url}**

---

## 방법 1: curl 명령어로 다운로드 (권장)

터미널에서 다음 명령어를 실행하세요:

```bash
curl -L -o "dataset_{dataset_key}.tar" \\
  -H "apikey: {AIHUB_APIKEY}" \\
  "{download_url}"
```

다운로드 후 압축 해제:
```bash
tar -xvf dataset_{dataset_key}.tar
```

## 방법 2: 브라우저에서 다운로드

⚠️ **주의**: 브라우저에서는 API 키 인증이 어려워 정상 작동하지 않을 수 있습니다.

다운로드 URL: `{download_url}`

브라우저 확장 프로그램(예: ModHeader)을 사용하여 다음 헤더를 추가해야 합니다:
- 헤더 이름: `apikey`
- 헤더 값: `{AIHUB_APIKEY}`

## 방법 3: aihubshell 스크립트 사용

이 저장소에 포함된 `aihubshell` 스크립트를 사용하면 자동으로 압축 해제 및 병합까지 수행됩니다.

```bash
# Windows (Git Bash 필요)
./aihubshell -mode d -datasetkey {dataset_key}

# 특정 파일만 다운로드
./aihubshell -mode d -datasetkey {dataset_key} -filekey {file_keys}
```

## 방법 4: Python으로 다운로드

```python
import httpx

url = "{download_url}"
headers = {{"apikey": "{AIHUB_APIKEY}"}}

with httpx.stream("GET", url, headers=headers, follow_redirects=True) as response:
    with open("dataset_{dataset_key}.tar", "wb") as f:
        for chunk in response.iter_bytes():
            f.write(chunk)

print("다운로드 완료!")
```

## 다운로드 정보

- **다운로드 URL**: `{download_url}`
- **파일 형식**: tar (압축된 데이터셋)
- **인증 방법**: HTTP 헤더에 API 키 포함
- **응답 크기**: 데이터셋에 따라 다름 (GB 단위일 수 있음)

## 주의사항

1. ⚠️ **다운로드 전에 `get_dataset_details` 도구로 파일 구조와 크기를 먼저 확인하세요**
2. 대용량 데이터셋은 다운로드에 시간이 오래 걸릴 수 있습니다
3. API 키는 절대 공유하지 마세요
4. 다운로드한 데이터는 AI Hub 이용약관에 따라 사용해야 합니다
5. 네트워크가 끊기면 처음부터 다시 다운로드해야 할 수 있습니다 (curl의 `-C -` 옵션으로 재개 가능)

## 다운로드 재개 (중단된 경우)

```bash
# curl로 다운로드 재개
curl -L -C - -o "dataset_{dataset_key}.tar" \\
  -H "apikey: {AIHUB_APIKEY}" \\
  "{download_url}"
```
"""

        return [TextContent(type="text", text=download_info)]

    else:
        return [TextContent(type="text", text=f"알 수 없는 도구: {name}")]


async def main():
    """MCP 서버 실행"""
    from mcp.server.stdio import stdio_server
    
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
