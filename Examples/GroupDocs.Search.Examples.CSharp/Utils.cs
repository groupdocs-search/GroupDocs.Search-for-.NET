using GroupDocs.Search.Common;
using GroupDocs.Search.Highlighters;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace GroupDocs.Search.Examples.CSharp
{
    class Utils
    {
        public const string LicensePath = @"C:/Licenses/GroupDocs.Search.lic";

#if NETCOREAPP
        public const string BasePath = @"../../../../";
#else
        public const string BasePath = @"../../../";
#endif

        public const string DocumentsPath = BasePath + @"Resources/Documents/";
        public const string DocumentsPath2 = BasePath + @"Resources/Documents2/";
        public const string DocumentsPath3 = BasePath + @"Resources/Documents3/";
        public const string DocumentsPath4 = BasePath + @"Resources/Documents4/";
        public const string ImagesPath = BasePath + @"Resources/Images/";
        public const string DocumentsPNG = BasePath + @"Resources/DocumentsPNG/";
        public const string PasswordProtectedDocumentsPath = BasePath + @"Resources/PasswordProtectedDocuments/";
        public const string LogPath = BasePath + @"Resources/Log/";
        public const string DocumentsUtf32Path = BasePath + @"Resources/DocumentsUtf32/";
        public const string ArchivesPath = BasePath + @"Resources/Archives/";
        public const string BusinessDocumentsPath = BasePath + @"Resources/BusinessDocuments/";

        public const string OldIndexPath = BasePath + @"Resources/Index_26_8/";

        public const string DocumentsZHPath = BasePath + @"Resources/zh/";

        // The folders of the model packages of the AI search: the "packages" folder of the "Models" folder of this repository,
        // where the scripts of that folder write the packages (python prepare_models.py).
        // See Models/README.md and the article "Models for AI search": https://docs.groupdocs.com/search/net/ai-search-models/
        public const string ModelsPath = BasePath + @"../Models/packages/";
        public const string NeuralTermsModelPath = ModelsPath + @"opensearch-neural-sparse-encoding-multilingual-v1-int8";
        public const string WordVectorsModelPath = ModelsPath + @"static-similarity-mrl-multilingual-v1";
        public const string PassageVectorsModelPath = ModelsPath + @"multilingual-e5-small";
        public const string RerankerModelPath = ModelsPath + @"mmarco-mMiniLMv2-L12-H384-v1";

        // The language model of the AI search: a service with the chat completions API.
        // The address is the one of Ollama on this computer; replace the name of the model by the name of a model of the service.
        // See the article "Language models" of the documentation for the addresses of other services.
        // The key of the API is needed by a cloud service only
        public const string LanguageModelAddress = "http://localhost:11434/v1";
        public const string LanguageModelName = "model-name";
        public const string LanguageModelApiKey = null;

        public static void TraceLibraryVersion()
        {
            string version = typeof(GroupDocs.Search.Index).Assembly.GetName().Version.ToString(3);
            Console.WriteLine("GroupDocs.Search for .NET " + version);
            Console.WriteLine();
        }

        public static void PrintHeader(params string[] parts)
        {
            Console.WriteLine();
            Console.WriteLine();
            Console.WriteLine();
            Console.WriteLine(("Example / " + string.Join(" / ", parts) + " ").PadRight(118, '='));
        }

        public static void PrintHeaderFromPath(string path)
        {
            string[] parts = path.Split(new char[] { '/' }, StringSplitOptions.RemoveEmptyEntries)
                .SkipWhile(part => part == ".")
                .TakeWhile(part => !(part.StartsWith("Index") && part.Length < 7))
                .ToArray();
            PrintHeader(parts);
        }

        /// <summary>
        /// Checks that the model packages of an example are prepared, and tells how to prepare the missing ones.
        /// </summary>
        /// <param name="modelFolders">The folders of the model packages.</param>
        /// <returns>True if every package is prepared; false if the example is to be skipped.</returns>
        public static bool AreModelsPrepared(params string[] modelFolders)
        {
            List<string> keys = new List<string>();
            bool hasOtherModel = false;
            foreach (string modelFolder in modelFolders)
            {
                if (File.Exists(Path.Combine(modelFolder, "model.json")))
                {
                    continue;
                }

                Console.WriteLine("The model package is not prepared: " + GetFullPath(modelFolder));
                string key = GetModelKey(modelFolder);
                if (key == null)
                {
                    hasOtherModel = true;
                }
                else if (!keys.Contains(key))
                {
                    keys.Add(key);
                }
            }

            if (keys.Count == 0 && !hasOtherModel)
            {
                return true;
            }

            Console.WriteLine("The example is skipped. The packages are prepared by the scripts of the Models folder (Python 3.10 or later):");
            Console.WriteLine("    cd " + GetFullPath(BasePath + @"../Models"));
            Console.WriteLine("    pip install -r requirements.txt");
            Console.WriteLine("    python prepare_models.py" + (hasOtherModel ? string.Empty : " --models " + string.Join(",", keys)));
            Console.WriteLine("See Models/README.md and https://docs.groupdocs.com/search/net/ai-search-models/");
            return false;
        }

        public static void TraceResult(string query, SearchResult result)
        {
            Console.WriteLine();
            Console.WriteLine("Query: " + query);
            Console.WriteLine("Documents: " + result.DocumentCount);
            Console.WriteLine("Occurrences: " + result.OccurrenceCount);
        }

        public static void TraceIndexedDocuments(Index index)
        {
            Console.WriteLine();
            Console.WriteLine("Indexed documents:");
            DocumentInfo[] documents = index.GetIndexedDocuments();
            for (int i = 0; i < documents.Length; i++)
            {
                Console.WriteLine("\t" + documents[i].FilePath);
            }
        }

        public static void Highlight(Index index, FoundDocument document, string filePath)
        {
            if (document == null) return;

            FileOutputAdapter outputAdapter = new FileOutputAdapter(OutputFormat.Html, filePath);
            DocumentHighlighter highlighter = new DocumentHighlighter(outputAdapter);
            index.Highlight(document, highlighter);
        }

        public static void CleanDirectory(string path)
        {
            try
            {
                if (Directory.Exists(path))
                {
                    Directory.Delete(path, true);
                }
            }
            catch (Exception ex)
            {
                Console.WriteLine(ex.Message);
            }
            try
            {
                Directory.CreateDirectory(path);
            }
            catch (Exception ex)
            {
                Console.WriteLine(ex.Message);
            }
        }

        public static void CopyFiles(string sourcePath, string destinationPath)
        {
            DirectoryInfo source = new DirectoryInfo(sourcePath);
            DirectoryInfo target = new DirectoryInfo(destinationPath);
            target.Create();

            foreach (DirectoryInfo dir in source.GetDirectories())
            {
                CopyFiles(dir.FullName, target.CreateSubdirectory(dir.Name).FullName);
            }

            foreach (FileInfo file in source.GetFiles())
            {
                file.CopyTo(Path.Combine(target.FullName, file.Name), true);
            }
        }

        private static string GetModelKey(string modelFolder)
        {
            // The keys of the models of the script prepare_models.py
            switch (modelFolder)
            {
                case WordVectorsModelPath:
                    return "word-vectors";
                case NeuralTermsModelPath:
                    return "neural-terms";
                case PassageVectorsModelPath:
                    return "passage-vectors";
                case RerankerModelPath:
                    return "reranker";
                default:
                    return null;
            }
        }

        public static string GetFullPath(string path)
        {
            string fullPath = Path.GetFullPath(path);
            string fixedPath = fullPath
                .Replace('\\', '/')
                .Replace('/', Path.DirectorySeparatorChar);
            return fixedPath;
        }
    }
}
