using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class AISearchQuickStart
    {
        public static void Run()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/AISearchQuickStart";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            // Most functions of the AI search read the text of the documents from the index
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Searching by a query in a natural language; no model is needed
            RankedSearchOptions options = new RankedSearchOptions();
            options.TextPassageDocumentCount = 10; // The first 10 documents get the best passages of their text
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);

            // Printing the found documents, the most relevant first
            for (int i = 0; i < result.DocumentCount; i++)
            {
                RankedDocument document = result.GetFoundDocument(i);
                Console.WriteLine(document.DocumentInfo.FilePath);
                if (document.PassageCount > 0)
                {
                    Console.WriteLine("    " + document.GetPassage(0).Text);
                }
            }
        }
    }
}
