using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;
using System.Collections.Generic;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class LanguageModels
    {
        public static void ConnectingAService()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/LanguageModels/ConnectingAService";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // A model of a service with the chat completions API: the address of the API, the name of the model
            // and the key of the API, if the service needs one; see the settings of the examples in the Utils class
            ChatCompletionLanguageModel model = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // The model is not kept in the index: it is set after every opening of the index
            index.AI.LanguageModel = model;

            Answer answer = index.AI.Ask("What is the notice period for early termination?");
            Console.WriteLine(answer.Status + ": " + answer.Text);
        }

        public static void ConfiguringTheClient()
        {
            Utils.PrintHeaderFromPath(@"./AdvancedUsage/AISearch/LanguageModels/ConfiguringTheClient");

            // A model of a cloud service; the key of the API is read from an environment variable
            string apiKey = Environment.GetEnvironmentVariable("OPENAI_API_KEY");
            ChatCompletionLanguageModel model =
                new ChatCompletionLanguageModel("https://api.openai.com/v1", "model-name", apiKey);

            // The time that a reply is waited for
            model.Timeout = TimeSpan.FromMinutes(2);

            // How many times a request is sent again when the service is busy
            model.RetryCount = 3;

            // A parameter of the service that the class does not send itself: the limit of the tokens of a reply
            model.SetParameter("max_completion_tokens", "2000");

            // A parameter that limits the reasoning of a model; its name and values depend on the service.
            // The value is a JSON text, so a string is written with its quotation marks
            model.SetParameter("reasoning_effort", "\"low\"");

            // A header that a gateway of the company requires
            model.SetHeader("X-Department", "legal");

            // No request is sent until an index uses the model
            Console.WriteLine("Address of the requests: " + model.Address);
            Console.WriteLine("Model: " + model.ModelName);
            Console.WriteLine("Timeout: " + model.Timeout);
            Console.WriteLine("Retries: " + model.RetryCount);
            Console.WriteLine("JSON Schema of a reply is sent: " + model.UseResponseSchema);
            Console.WriteLine("Temperature 0 is sent: " + model.UseZeroTemperature);
        }

        public static void CountingRequestsAndTokens()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/LanguageModels/CountingRequestsAndTokens";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            ChatCompletionLanguageModel model = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);
            index.AI.LanguageModel = model;

            // Reading the counters before the operation
            long requests = model.RequestCount;
            long read = model.InputTokenCount;
            long written = model.OutputTokenCount;

            Answer answer = index.AI.Ask("What is the notice period for early termination?");

            // What the operation has cost, as the service counts it
            Console.WriteLine("Requests: " + (model.RequestCount - requests));
            Console.WriteLine("Tokens that the model has read: " + (model.InputTokenCount - read));
            Console.WriteLine("Tokens that the model has written: " + (model.OutputTokenCount - written));
        }

        public static void AddressWithParameters()
        {
            Utils.PrintHeaderFromPath(@"./AdvancedUsage/AISearch/LanguageModels/AddressWithParameters");

            // An address with a parameter: the requests go to
            // https://host.example.com/openai/deployments/my-deployment/chat/completions?api-version=2024-10-21
            ChatCompletionLanguageModel model = new ChatCompletionLanguageModel(
                "https://host.example.com/openai/deployments/my-deployment?api-version=2024-10-21",
                null);

            // The key in a header of the service instead of the Authorization header
            model.SetHeader("api-key", Environment.GetEnvironmentVariable("SERVICE_API_KEY"));

            Console.WriteLine("Address of the requests: " + model.Address);
        }

        public static void ImplementingTheInterface()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/LanguageModels/ImplementingTheInterface";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // The language model of the application prints the requests of the library and their replies
            ChatCompletionLanguageModel service = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);
            index.AI.LanguageModel = new TracingLanguageModel(service);

            Answer answer = index.AI.Ask("What is the notice period for early termination?");
            Console.WriteLine(answer.Status + ": " + answer.Text);
        }

        // A language model of the application. It turns a request of the library into the messages of a chat,
        // prints them and passes the request to another language model.
        // In a real application, the Generate method calls a model or a service with the messages
        public class TracingLanguageModel : ILanguageModel
        {
            private readonly ILanguageModel model;
            private readonly object syncRoot = new object();

            public TracingLanguageModel(ILanguageModel model)
            {
                this.model = model;
            }

            // The method can be called by several threads at the same time
            public LanguageModelResponse Generate(LanguageModelRequest request)
            {
                // The roles and the texts of the messages of a chat
                List<KeyValuePair<string, string>> messages = new List<KeyValuePair<string, string>>();
                messages.Add(new KeyValuePair<string, string>("system", request.Instructions));
                for (int i = 0; i < request.MessageCount; i++)
                {
                    LanguageModelMessage message = request.GetMessage(i);
                    string role = message.Role == LanguageModelRole.User ? "user" : "assistant";
                    messages.Add(new KeyValuePair<string, string>(role, message.Text));
                }

                // The JSON Schema of the reply, or null
                string schema = request.ResponseSchema;

                lock (syncRoot)
                {
                    foreach (KeyValuePair<string, string> message in messages)
                    {
                        Console.WriteLine("[" + message.Key + "] " + Shorten(message.Value));
                    }
                    Console.WriteLine("[schema] " + (schema == null ? "none" : schema.Length + " characters"));
                }

                // A reply that is not needed any more is not requested
                if (request.Cancellation.IsCancelled)
                {
                    return new LanguageModelResponse(string.Empty);
                }

                // The reply is the text of the model as it is: the library finds the JSON object in it itself
                LanguageModelResponse response = model.Generate(request);
                lock (syncRoot)
                {
                    Console.WriteLine("[reply] " + Shorten(response.Text));
                }
                return response;
            }

            private static string Shorten(string text)
            {
                const int MaxLength = 160;
                if (text == null)
                {
                    return string.Empty;
                }

                string line = text.Replace("\r", " ").Replace("\n", " ");
                return line.Length <= MaxLength ? line : line.Substring(0, MaxLength) + "...";
            }
        }
    }
}
