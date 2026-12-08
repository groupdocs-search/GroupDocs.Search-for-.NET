using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;
using System.Collections.Generic;
using System.IO;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class SuggestingSynonyms
    {
        public static void GettingTheSuggestions()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/GettingTheSuggestions";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Setting the language model of the index
            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // A few words about the collection help the model to choose the meaning of a word
            SynonymSuggestionOptions options = new SynonymSuggestionOptions();
            options.AdditionalInstructions = "The documents are contracts, invoices and reports of a company, mostly in English.";

            // The index chooses the words to examine and asks the model about them
            SynonymSuggestions suggestions = index.AI.SuggestSynonyms(options);

            PrintSuggestions(suggestions);
        }

        public static void WordsOfTheApplication()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/WordsOfTheApplication";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // The words that the users search for; a text is divided into words by the rules of the index
            SynonymSuggestionOptions options = new SynonymSuggestionOptions();
            options.Words = new string[] { "landlord", "early termination", "apartment rent" };
            options.IndexedSynonymsOnly = true; // Only the synonyms that the documents of the index have
            SynonymSuggestions suggestions = index.AI.SuggestSynonyms(options);

            PrintSuggestions(suggestions);
        }

        public static void AddingTheAcceptedSynonyms()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/AddingTheAcceptedSynonyms";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string reviewFile = @"./AdvancedUsage/AISearch/SuggestingSynonyms/Synonyms.txt";

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // Writing the suggestions to a file for a review
            SynonymSuggestions suggestions = index.AI.SuggestSynonyms();
            suggestions.ExportSynonyms(reviewFile);
            Console.WriteLine("Suggested pairs: " + suggestions.SynonymPairCount + ", file: " + Utils.GetFullPath(reviewFile));

            // In an application, a person reviews the file at this point and deletes the pairs that are wrong

            // After the review: adding the pairs of the file to the synonym dictionary of the index
            index.Dictionaries.SynonymDictionary.ImportDictionary(reviewFile);

            // The synonym search uses the new pairs
            SearchOptions searchOptions = new SearchOptions();
            searchOptions.UseSynonymSearch = true;
            string query = "landlord";
            SearchResult result = index.Search(query, searchOptions);

            Utils.TraceResult(query, result);
        }

        public static void TakingMutualPairs()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/TakingMutualPairs";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            SynonymSuggestions suggestions = index.AI.SuggestSynonyms();

            // Taking the pairs that the model has named from both sides and that the documents have.
            // A mutual pair can be given for both of its words, so it is taken once
            List<string[]> accepted = new List<string[]>();
            HashSet<string> acceptedKeys = new HashSet<string>(StringComparer.Ordinal);
            foreach (ExaminedWord word in suggestions)
            {
                for (int i = 0; i < word.SynonymCount; i++)
                {
                    SuggestedSynonym synonym = word.GetSynonym(i);
                    if (synonym.IsMutual && word.DocumentCount > 0 && synonym.DocumentCount > 0)
                    {
                        // A word has no line breaks, so a line break divides the words of a key
                        string key = string.CompareOrdinal(word.Word, synonym.Word) < 0 ?
                            word.Word + "\n" + synonym.Word :
                            synonym.Word + "\n" + word.Word;
                        if (acceptedKeys.Add(key))
                        {
                            accepted.Add(new string[] { word.Word, synonym.Word });
                        }
                    }
                }
            }
            index.Dictionaries.SynonymDictionary.AddRange(accepted);

            Console.WriteLine("Accepted pairs: " + accepted.Count);
            foreach (string[] pair in accepted)
            {
                Console.WriteLine("    " + pair[0] + " - " + pair[1]);
            }
        }

        public static void WorkingInParts()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/WorkingInParts";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string reviewFolder = @"./AdvancedUsage/AISearch/SuggestingSynonyms/Review/";

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // Getting the words without a model: the list can be reviewed and shortened
            string[] words = index.AI.GetDistinctiveWords(2000);
            Console.WriteLine("Distinctive words: " + words.Length);

            // Asking the model about 200 words at a time: a failure of the service loses only one part
            Directory.CreateDirectory(reviewFolder);
            for (int start = 0; start < words.Length; start += 200)
            {
                int count = Math.Min(200, words.Length - start);
                string[] part = new string[count];
                Array.Copy(words, start, part, 0, count);

                SynonymSuggestionOptions options = new SynonymSuggestionOptions();
                options.Words = part;
                SynonymSuggestions suggestions = index.AI.SuggestSynonyms(options);

                string reviewFile = reviewFolder + "Synonyms" + (start / 200 + 1) + ".txt";
                suggestions.ExportSynonyms(reviewFile);
                Console.WriteLine(reviewFile + ": " + suggestions.SynonymPairCount + " pairs");
            }
        }

        private static void PrintSuggestions(SynonymSuggestions suggestions)
        {
            // Printing the suggestions with the numbers of the documents that have the words
            foreach (ExaminedWord word in suggestions)
            {
                for (int i = 0; i < word.SynonymCount; i++)
                {
                    SuggestedSynonym synonym = word.GetSynonym(i);
                    Console.WriteLine(
                        word.Word + " (" + word.DocumentCount + ") - " +
                        synonym.Word + " (" + synonym.DocumentCount + ")" +
                        (synonym.IsMutual ? ", mutual" : string.Empty));
                }
            }
        }
    }
}
