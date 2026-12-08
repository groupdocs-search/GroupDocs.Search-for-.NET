using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class RankedSearch
    {
        public static void PerformingASearch()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RankedSearch/PerformingASearch";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Searching by a query in a natural language
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");

            // Printing the found documents, the most relevant first
            Console.WriteLine("Documents: " + result.DocumentCount);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.Score.ToString("F4") + "  " + document.DocumentInfo.FilePath);
            }
        }

        public static void LimitingTheDocuments()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RankedSearch/LimitingTheDocuments";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // The exact conditions: the word "lease" and a date of 2020 in the text of a document
            SearchQuery word = SearchQuery.CreateWordQuery("lease");
            SearchQuery dates = SearchQuery.CreateDateRangeQuery(new DateTime(2020, 1, 1), new DateTime(2020, 12, 31));

            RankedSearchOptions options = new RankedSearchOptions();
            options.Filter = SearchQuery.CreateAndQuery(word, dates);
            options.SearchDocumentFilter = SearchDocumentFilter.CreateFileExtension(".pdf");

            // Only the documents that the filters accept are ranked
            RankedSearchResult result = index.AI.Search("early termination by the tenant", options);

            Console.WriteLine("Documents: " + result.DocumentCount);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.Score.ToString("F4") + "  " + document.DocumentInfo.FilePath);
            }
        }

        public static void ChannelsAndPassages()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RankedSearch/ChannelsAndPassages";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents: the passages are made of the stored text
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            RankedSearchOptions options = new RankedSearchOptions();
            options.MaxResultCount = 5;
            options.MaxPassagesPerDocument = 2;
            options.TextPassageDocumentCount = 5;

            RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);
            Console.WriteLine("Used channels: " + result.UsedChannels);

            // The documents of this index are not encoded, so only the text channel ranks them.
            // In an encoded index, the other channels rank the documents too
            RankingChannels[] channels = new RankingChannels[]
            {
                RankingChannels.Text,
                RankingChannels.NeuralTerms,
                RankingChannels.PassageVectors,
            };
            for (int i = 0; i < result.DocumentCount; i++)
            {
                RankedDocument document = result.GetFoundDocument(i);
                Console.WriteLine(document.DocumentInfo.FilePath + ", score " + document.Score.ToString("F4"));
                foreach (RankingChannels channel in channels)
                {
                    int rank = document.GetRank(channel);
                    if (rank > 0)
                    {
                        string weight = document.GetWeight(channel).ToString("F2");
                        Console.WriteLine("    " + channel + ": place " + rank + ", weight " + weight);
                    }
                }

                for (int j = 0; j < document.PassageCount; j++)
                {
                    FoundPassage passage = document.GetPassage(j);
                    Console.WriteLine("    [" + passage.FieldName + ", " + passage.Channels + "] " + passage.Text);
                }
            }
        }
    }
}
