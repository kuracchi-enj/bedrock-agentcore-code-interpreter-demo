# Amazon Bedrock AgentCore Code Interpreter Demo

Strands Agentsで作成したAIエージェントをAmazon Bedrock AgentCore Runtimeへ
デプロイし、AWS管理版AgentCore Code Interpreterの実行証跡を確認する検証環境です。

CDKは以下を作成します。

- Strandsエージェント用ECR Repository
- ARM64 Dockerイメージのビルドと専用ECRへのコピー
- Amazon Bedrock AgentCore Runtime
- Runtime用IAMロール

Code InterpreterにはAWS管理版の`aws.codeinterpreter.v1`を使用するため、
`AWS::BedrockAgentCore::CodeInterpreterCustom`は作成しません。

## Prerequisites

- Python 3.12
- Docker
- AWS CLIおよびAWS CDK CLI
- CDK bootstrap済みのAWSアカウント
- `ap-northeast-1`でClaude Sonnet 4.6を利用できること

```bash
aws sts get-caller-identity
export AWS_REGION=ap-northeast-1
```

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

初回のみCDK bootstrapを実行します。

```bash
cdk bootstrap
```

## Test and Deploy

```bash
pytest
cdk synth
cdk deploy
```

別のBedrockモデルIDを使う場合はCDK contextで指定します。

```bash
cdk deploy -c modelId=your-model-or-inference-profile-id
```

## Verify

AgentCoreコンソールで`AgentCoreCodeInterpreterDemoRuntime`を選び、
次のJSONを送信します。

```json
{
  "prompt": "Pythonで最初の10個のフィボナッチ数を計算してください"
}
```

応答例:

```json
{
  "response": "実行結果に基づく回答",
  "evidence": {
    "requestId": "xxxxxxxxxx-xxxx-xxxx-xxxxx-xxxxxxxxxx",
    "codeInterpreter": {
      "used": true,
      "successful": true,
      "invocationCount": 1,
      "durationMs": 1234
    }
  }
}
```

`used`はStrandsの実際の`code_interpreter`ツールイベントが存在した場合だけ
`true`になります。モデルが回答文で「実行した」と述べただけでは`true`になりません。

AgentCore RuntimeのCloudWatch Logsで、応答の`requestId`を検索します。
詳細証跡は1行JSONで記録されます。

```json
{
  "event": "code_interpreter_evidence",
  "requestId": "xxxxxxxxxx-xxxx-xxxx-xxxxx-xxxxxxxxxx",
  "toolUseId": "tooluse_...",
  "phase": "completed",
  "action": "executeCode",
  "language": "python",
  "code": {
    "value": "print(...)",
    "truncated": false,
    "originalChars": 10
  },
  "result": {
    "value": "[...]",
    "truncated": false,
    "originalChars": 20
  },
  "durationMs": 1234
}
```

ログ上限は既定で4000文字です。コードまたは結果が上限を超えると、
`truncated: true`と元の文字数を記録します。検証ログには入力コードと結果が含まれるため、
機密情報を入力しないでください。

## Remove

```bash
cdk destroy
```

この検証構成ではECR Repositoryも削除されます。

